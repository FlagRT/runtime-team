"""Verify FlagPerf Oracle precision diff receipts, negative guard, archive and offline HTML."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stage(name):
    Path('stage').write_text(name)


def read(path):
    return json.loads(Path(path).read_bytes())


def cli(*args):
    return subprocess.check_output([sys.executable, '-m', 'flagprof', *args])


def check_inspect(doc):
    require(doc['schema'] == 'inspect/2' and doc['run']['manifest_status'] == 'complete'
            and doc['tensor']['status'] == 'available' and doc['tensor']['verified_blobs'] > 0,
            'accuracy store integrity')
    return doc['tensor']['verified_blobs']


def offline_html(folder, expected_layers, expected_ops, first_key):
    text = (folder / 'report.html').read_text()
    require('id="report-config"' in text and '</html>' in text, 'missing report')
    config = json.loads(re.search(r'<script id="report-config" type="application/json">(.*?)</script>',
                                  text, re.S)[1])
    require(config['meta']['schema'] == 'flagprof-result-view/1', 'HTML schema')
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith('data:') or (not src.startswith('/') and '..' not in src
                and (folder / src).is_file()), 'missing offline asset ' + src)
    rows = {}
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, text, re.S):
        batch = json.loads(body)

        def unpack(item):
            if not isinstance(item, list):
                return item
            vals = [unpack(v) for v in item[1:]]
            return vals if item[0] is None else dict(zip(batch['keys'][item[0]], vals))

        rows.setdefault(section, []).extend(unpack(r) for r in batch['rows'])
    require(len(rows.get('oracle.identity_diff', ())) > 0, 'HTML missing oracle.identity_diff')
    require(len(rows.get('oracle.layer', ())) == expected_layers, 'HTML oracle.layer count mismatch')
    require(len(rows.get('oracle.op_sensitivity', ())) == expected_ops, 'HTML oracle.op_sensitivity count mismatch')
    if first_key is not None:
        first_rows = rows.get('oracle.first_divergence', ())
        require(first_rows and first_rows[0].get('call_key') == first_key, 'HTML first_divergence mismatch')


def compact_layer(row):
    worst = row.get('worst') or {}
    out = dict(
        scope=row['scope'],
        boundary=row['boundary'],
        digest_equal=row.get('digest_equal'),
        levels=row.get('levels'),
        valid_elements=row.get('valid_elements'),
        differing_elements=row.get('differing_elements'),
        differing_fraction=row.get('differing_fraction'),
        nonfinite_pair_mismatches=row.get('nonfinite_pair_mismatches', 0),
        sample_cosine_min=row.get('sample_cosine_min'),
    )
    if 'numeric_equal' in row:
        out['numeric_equal'] = row['numeric_equal']
    for k in ('max_abs', 'mae', 'mse', 'relative_l2'):
        if k in worst:
            out[k] = worst[k]['value']
    return out


def verify(mode):
    stage('T04')
    summary = read('job/summary.json')
    lock = read('versions.json')
    artifacts = summary['artifacts']

    def find_artifact(kind, variant=None):
        matches = [Path(a['path']) for a in artifacts
                   if a['type'] == kind and (variant is None or a.get('variant') == variant)]
        require(len(matches) == 1, f'missing unique artifact {kind}/{variant}')
        return matches[0]

    ref_store = find_artifact('store', 'ref')
    cmp_store = find_artifact('store', 'cmp')
    ref_inspect = read(find_artifact('inspection', 'ref'))
    cmp_inspect = read(find_artifact('inspection', 'cmp'))
    declare_path = find_artifact('declaration')
    result_path = find_artifact('result', 'comparison')
    report_path = find_artifact('report', 'comparison')

    from flagprof.workflow.receipts import store_states
    side_info = {}
    for side, store_path in (('ref', ref_store), ('cmp', cmp_store)):
        runner_path = Path('job/runs') / side / 'runner-outputs/runner.json'
        runner = read(runner_path)
        ident = runner['oracle_identity']
        require(ident['model_files']['model.safetensors'] == lock['model_sha256']
                and ident['inputs_sha256'] == lock['inputs_sha256'], side + ' model/input identity')
        run_rec, = runner['runs']
        require(runner['batch_size'] == 1 and runner['model'] == '/workspace/models/Qwen3-Embedding-0.6B'
                and ident['device'] == 'npu:0' and run_rec['forwards'] == len(run_rec['outputs']) == 1
                and all(o['shape'] == [1, 1024] for o in run_rec['outputs']),
                side + ' embedding runner check')
        if side == 'ref' or mode == 'native':
            require(all(o['finite'] for o in run_rec['outputs']), side + ' non-finite output')
        attach, = store_states(str(store_path))
        side_info[side] = dict(
            run_id=store_path.name,
            dtype=ident['dtype'],
            output_finite=[o['finite'] for o in run_rec['outputs']],
            output_sha256=[o['sha256'] for o in run_rec['outputs']],
            compiler=attach.get('compiler_identity') or ident.get('compiler'),
            jit=attach.get('compiler_execution') or {},
            flaggems=attach['effective_config']['flaggems'],
            include=attach['effective_config']['flaggems_include'],
            gems_sha256=(attach.get('flaggems_identity') or {}).get('source_sha256'),
        )

    if mode == 'native':
        require(side_info['ref']['dtype'] == 'float32' and side_info['cmp']['dtype'] == 'bfloat16',
                'native cross-precision dtypes')
        require(side_info['ref']['flaggems'] == 'off' and side_info['cmp']['flaggems'] == 'off'
                and side_info['ref']['compiler']['provider'] == 'vendor'
                and side_info['cmp']['compiler']['provider'] == 'vendor', 'native path identity')
    else:
        require(side_info['ref']['dtype'] == 'bfloat16' and side_info['cmp']['dtype'] == 'bfloat16',
                'components BF16 dtypes')

    stage('T05')
    require(summary['schema'] == 'flagprof-workflow-summary/1' and summary['status'] == 'complete'
            and summary['exit_code'] == 0
            and [s['id'] for s in summary['steps']] == ['ref.record', 'ref.inspect', 'cmp.record', 'cmp.inspect', 'compare']
            and all(s['exit_code'] == 0 for s in summary['steps']), 'workflow steps')
    for side, store_path in (('ref', ref_store), ('cmp', cmp_store)):
        receipt = read(store_path / 'record-status.json')
        require(receipt['status'] == 'complete' and receipt['exit_code'] == 0, side + ' record-status')
    ref_blobs = check_inspect(ref_inspect)
    cmp_blobs = check_inspect(cmp_inspect)

    stage('T06')
    oracle_doc = read(result_path)
    require(oracle_doc['schema'] == 'oracle-result/1'
            and oracle_doc['comparison_status'] in ('comparable', 'partial')
            and oracle_doc['blocking_fields'] == [], 'oracle comparable status')
    panels = oracle_doc['results']
    id_panel = panels['oracle.identity_diff']
    layer_panel = panels['oracle.layer']
    first_panel = panels['oracle.first_divergence']
    op_panel = panels['oracle.op_sensitivity']

    require(id_panel['status'] == 'ok', 'oracle.identity_diff status')
    id_by_field = {r['field']: r for r in id_panel['data']}
    for row in id_panel['data']:
        if row['requirement'] == 'must_equal':
            require(row['equal'] is True, 'must_equal failed: ' + row['field'])
    if mode == 'native':
        require(id_by_field['dtype']['equal'] is False and id_by_field['dtype']['declared'] is True,
                'declared dtype difference')
    else:
        require(id_by_field['flaggems']['equal'] is False and id_by_field['flaggems']['declared'] is True
                and id_by_field['include']['equal'] is False and id_by_field['include']['declared'] is True,
                'declared flaggems/include difference')

    alignment = layer_panel['coverage']['alignment']
    require(layer_panel['status'] == 'ok' and alignment['only_ref'] == 0 and alignment['only_cmp'] == 0
            and alignment['misaligned_shape'] == 0 and alignment['unscoped'] == 0, 'layer alignment')
    layer_rows = layer_panel['data']
    block_rows = {r['scope']: compact_layer(r) for r in layer_rows if re.fullmatch(r'<root>\.layers\.\d+', r['scope'])}
    require(len(block_rows) == 28, f'expected 28 transformer blocks, got {len(block_rows)}')
    final_rows = [r for r in layer_rows if r['scope'] == '<root>' and r['boundary'] == 'output']
    require(len(final_rows) == 1, 'final output boundary')
    final_summary = compact_layer(final_rows[0])
    require(all(r['levels'] == ['full'] for r in layer_rows), 'full tensor comparisons')

    require(first_panel['status'] == 'ok' and len(first_panel['data']) == 1, 'first_divergence panel')
    first_rec = first_panel['data'][0]
    first_inequal = first_rec.get('first_inequal')
    if mode == 'native':
        require(first_inequal is not None and first_inequal.get('numeric_difference_observed') is True,
                'expected cross-precision divergence')

    require(op_panel['status'] in ('ok', 'partial') and len(op_panel['data']) > 0, 'op_sensitivity panel')
    op_rows = op_panel['data']
    op_introduced = [r for r in op_rows if r.get('introduced')]
    op_input_status = Counter(r.get('input_status') for r in op_rows)
    replay_statuses = Counter(r.get('replay_status') for r in op_rows)
    top_ops = [dict(call_key=r['call_key'], boundary=r['boundary'], input_status=r.get('input_status'),
                    introduced=r.get('introduced'), max_abs=r.get('max_abs'),
                    relative_l2=r.get('relative_l2'), nonfinite_pair_mismatches=r.get('nonfinite_pair_mismatches', 0),
                    replay_status=r.get('replay_status'),
                    expected_route=r.get('expected_route'))
               for r in (op_introduced[:5] if op_introduced else
                         ([r for r in op_rows if r.get('input_status') == 'different'][:5] or op_rows[:5]))]

    stage('T07')
    cli('report', 'oracle', '--ref', str(ref_store), '--cmp', str(cmp_store), '--out', 'negative-undeclared')
    neg_doc = read('negative-undeclared/result.json')
    neg_id = neg_doc['results']['oracle.identity_diff']
    require(neg_doc['comparison_status'] == 'not_comparable'
            and neg_id['status'] == 'unavailable'
            and neg_doc['paired_tensors'] == 0
            and neg_doc['results']['oracle.layer']['status'] == 'unavailable'
            and len(neg_doc['blocking_fields']) > 0, 'negative undeclared guard')
    expected_block = {'dtype'} if mode == 'native' else {'flaggems', 'include'}
    require(expected_block.issubset(set(neg_doc['blocking_fields'])),
            f'unexpected blocking fields: {neg_doc["blocking_fields"]}')

    stage('T08')
    cli('delivery', 'publish', str(ref_store), str(cmp_store), '--out', 'archive')
    archive = json.loads(cli('delivery', 'verify', 'archive'))
    require(archive['status'] == 'verified', 'archive verify')
    restored = json.loads(cli('delivery', 'restore', 'archive', '--out', 'restored'))
    mapping = restored['mapping']
    restored_roots = [mapping[k] for k in sorted(mapping) if k.startswith('root-')]
    require(len(restored_roots) == 2, 'restored two stores')
    restored_by_id = {}
    for root in restored_roots:
        chk = json.loads(cli('inspect', root, '--verify', '--json'))
        blobs = check_inspect(chk)
        restored_by_id[chk['run']['run_id']] = (root, blobs, chk)
    require(set(restored_by_id) == {side_info['ref']['run_id'], side_info['cmp']['run_id']}, 'restored run_ids')
    require(restored_by_id[side_info['ref']['run_id']][1] == ref_blobs
            and restored_by_id[side_info['cmp']['run_id']][1] == cmp_blobs, 'restored blob counts')
    restored_ref = restored_by_id[side_info['ref']['run_id']][0]
    restored_cmp = restored_by_id[side_info['cmp']['run_id']][0]
    Path('restored-inspect.json').write_text(json.dumps(dict(
        ref=restored_by_id[side_info['ref']['run_id']][2],
        cmp=restored_by_id[side_info['cmp']['run_id']][2]), indent=2))
    cli('report', 'oracle', '--ref', restored_ref, '--cmp', restored_cmp,
        '--declare', str(declare_path), '--out', 'restored-oracle')
    re_oracle = read('restored-oracle/result.json')
    require(re_oracle['comparison_status'] == oracle_doc['comparison_status']
            and re_oracle['paired_tensors'] == oracle_doc['paired_tensors']
            and re_oracle['paired_boundaries'] == oracle_doc['paired_boundaries']
            and re_oracle['results']['oracle.layer']['data'] == layer_rows,
            'restored oracle parity')

    first_key = first_inequal['call_key'] if first_inequal else None
    offline_html(report_path.parent, len(layer_rows), len(op_rows), first_key)
    cli('report', 'render', '--source', str(report_path.parent), '--out', 'redrawn')
    offline_html(Path('redrawn'), len(layer_rows), len(op_rows), first_key)

    extra = {}
    if mode == 'components':
        stage('T10')
        cmp_meta = side_info['cmp']
        ref_meta = side_info['ref']
        require(ref_meta['compiler']['provider'] == 'flagtree'
                and cmp_meta['compiler']['provider'] == 'flagtree'
                and ref_meta['flaggems'] == 'off'
                and cmp_meta['flaggems'] == 'on'
                and cmp_meta['include'] == ['mul', 'rsqrt']
                and (cmp_meta['jit'].get('run_calls') or 0) > 0,
                'components activation')
        routed = Counter(r['expected_route'].get('impl') for r in op_rows
                         if (r.get('expected_route') or {}).get('registered'))
        require(set(routed).issubset({'mul', 'rsqrt'}) and len(routed) > 0,
                f'expected FlagGems route attribution in layers.0, got {dict(routed)}')
        extra['routed_ops_in_layer0'] = dict(routed)
        extra['introduced_routes'] = op_panel['coverage'].get('introduced_routes', [])

    return dict(
        mode=mode,
        device=read('device.json'),
        sides=side_info,
        verified_blobs=dict(ref=ref_blobs, cmp=cmp_blobs),
        config_sha256=hashlib.sha256(Path(mode + '.yaml').read_bytes()).hexdigest(),
        declaration=oracle_doc['declaration'],
        comparison_status=oracle_doc['comparison_status'],
        paired_tensors=oracle_doc['paired_tensors'],
        paired_boundaries=oracle_doc['paired_boundaries'],
        alignment=alignment,
        final_output=final_summary,
        first_divergence=dict(
            call_key=first_inequal['call_key'],
            scope=first_inequal['scope'],
            boundary=first_inequal['boundary'],
            max_abs=first_inequal.get('max_abs'),
            relative_l2=first_inequal.get('relative_l2'),
            cosine_similarity=first_inequal.get('cosine_similarity'),
            last_equal_boundary=first_inequal.get('last_equal_boundary'),
            wording=first_inequal.get('wording'),
        ) if first_inequal else None,
        layers=block_rows,
        op_sensitivity=dict(
            status=op_panel['status'],
            total=len(op_rows),
            introduced=len(op_introduced),
            input_status=dict(op_input_status),
            replay_status=dict(replay_statuses),
            top=top_ops,
        ),
        negative_guard=dict(
            comparison_status=neg_doc['comparison_status'],
            identity_status=neg_id['status'],
            notes=neg_id['notes'],
            blocking_fields=neg_doc['blocking_fields'],
            paired_tensors=neg_doc['paired_tensors'],
        ),
        archive=archive,
        restored='verified+oracle-parity',
        offline='original+redrawn',
        **extra,
    )


if __name__ == '__main__':
    Path('metrics.json').write_text(json.dumps(verify(sys.argv[1]), ensure_ascii=False, indent=2))
