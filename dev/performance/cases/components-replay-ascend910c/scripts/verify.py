"""Verify F06 component comparison (accuracy + perf) and dual operator replay (softmax + pow.Tensor_Scalar)."""
from collections import Counter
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
    return subprocess.check_output([sys.executable, '-B', '-m', 'flagprof', *args])


def offline_html(folder, *, expected_schema='flagprof-result-view/1', min_sections=1):
    folder = Path(folder)
    path = folder / 'report.html'
    require(path.is_file(), f'missing report.html in {folder}')
    text = path.read_text(encoding='utf-8')
    require('id="report-config"' in text and '</html>' in text, f'incomplete HTML in {folder}')
    config = json.loads(re.search(r'<script id="report-config" type="application/json">(.*?)</script>',
                                  text, re.S)[1])
    require(config['meta']['schema'] == expected_schema, f'bad HTML schema in {folder}')
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith('data:') or (not src.startswith('/') and '..' not in src
                and (folder / src).is_file()), f'external/missing asset {src} in {folder}')
    sections = {}
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, text, re.S):
        batch = json.loads(body)

        def unpack(item):
            if not isinstance(item, list):
                return item
            vals = [unpack(v) for v in item[1:]]
            return vals if item[0] is None else dict(zip(batch['keys'][item[0]], vals))

        sections.setdefault(section, []).extend(unpack(r) for r in batch['rows'])
    require(len(sections) >= min_sections, f'HTML sections too few in {folder}: {list(sections)}')
    return {k: len(v) for k, v in sections.items()}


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
    for k in ('max_abs', 'mae', 'mse', 'relative_l2'):
        if k in worst:
            out[k] = worst[k]['value']
    return out


def run_replay_case(label, base_replay_yaml, call_key, perf_ref_store, perf_cmp_store, *, expect_cmp_route=False):
    job = Path(f'/tmp/compreplay/job-replay-{label}')
    common = [
        'run', str(base_replay_yaml),
        '--set', f'replay.call_key={call_key}',
        '--set', f'replay.perf_ref_run={perf_ref_store}',
        '--set', f'replay.perf_cmp_run={perf_cmp_store}',
    ]
    chk = cli(*common, '--check')
    Path(f'check-replay-{label}.log').write_bytes(chk)
    dry = cli(*common, '--dry-run', '--json')
    Path(f'dry-run-replay-{label}.json').write_bytes(dry)
    wf_raw = cli(*common, '--out', str(job), '--json')
    Path(f'workflow-replay-{label}.json').write_bytes(wf_raw)

    wf = json.loads(wf_raw)
    require(wf['schema'] == 'flagprof-workflow-summary/1' and wf['status'] == 'complete'
            and wf['exit_code'] == 0 and all(s['exit_code'] == 0 for s in wf['steps']),
            f'replay {label} workflow failed: {wf}')

    rep_dir = job / 'report'
    rdoc = read(rep_dir / 'result.json')
    rpanel = rdoc['results'].get('oracle.replay') or {}
    require(rpanel.get('status') == 'ok', f'replay {label} oracle.replay status={rpanel.get("status")}')
    rows = rpanel.get('data') or []
    require(len(rows) == 2 and {r['input_side'] for r in rows} == {'ref', 'cmp'},
            f'replay {label} expected 2 input sides, got {rows}')
    by_side = {r['input_side']: r for r in rows}
    for side_key, row in by_side.items():
        require(row['valid'] is True and not row.get('reasons')
                and row['call_key'] == call_key
                and row['self_reproduction']['ref']['digest_equal'] is True
                and row['self_reproduction']['cmp']['digest_equal'] is True,
                f'replay {label} ({side_key}) self-repro or validity failed: {row}')
        if expect_cmp_route:
            cmp_route = (row.get('routes') or {}).get('cmp') or {}
            require(cmp_route.get('condition') == 'on' and len(cmp_route.get('observed') or []) > 0
                    and not cmp_route.get('observation_errors'),
                    f'replay {label} ({side_key}) expected FlagGems route observation: {cmp_route}')

    replay_stores = {}
    for art in wf['artifacts']:
        if art['type'] == 'replay-store':
            replay_stores[art['variant']] = Path(art['path'])
    require(set(replay_stores) == {'ref', 'cmp'}, f'replay {label} missing replay stores: {replay_stores}')

    return dict(
        label=label,
        call_key=call_key,
        job_dir=str(job),
        report_dir=str(rep_dir),
        replay_stores={k: str(v) for k, v in replay_stores.items()},
        steps=[dict(id=s['id'], exit_code=s['exit_code'], elapsed_s=s.get('elapsed_s')) for s in wf['steps']],
        panel_status=rpanel['status'],
        by_input_side={
            k: dict(
                valid=r['valid'],
                digest_equal=r['metrics']['digest_equal'],
                max_abs=r['metrics']['max_abs'],
                relative_l2=r['metrics']['relative_l2'],
                ulp_max=r['metrics']['ulp_max'],
                self_repro_ref_digest_equal=r['self_reproduction']['ref']['digest_equal'],
                self_repro_cmp_digest_equal=r['self_reproduction']['cmp']['digest_equal'],
                ref_route_condition=(r.get('routes') or {}).get('ref', {}).get('condition'),
                cmp_route_condition=(r.get('routes') or {}).get('cmp', {}).get('condition'),
                cmp_route_observed=(r.get('routes') or {}).get('cmp', {}).get('observed'),
                performance_links_count=len(r.get('performance_links') or []),
            )
            for k, r in by_side.items()
        },
        package=rows[0]['evidence']['package'],
    )


def verify(die):
    stage('T04')
    lock = read('versions.json')
    dev_info = read('device.json')
    acc_wf = read('job-accuracy/summary.json')
    perf_wf = read('job-perf/summary.json')

    def find_art(wf, kind, variant=None):
        matches = [Path(a['path']) for a in wf['artifacts']
                   if a['type'] == kind and (variant is None or a.get('variant') == variant)]
        require(len(matches) == 1, f'missing unique artifact {kind}/{variant}')
        return matches[0]

    acc_ref_store = find_art(acc_wf, 'store', 'ref')
    acc_cmp_store = find_art(acc_wf, 'store', 'cmp')
    perf_ref_store = find_art(perf_wf, 'store', 'ref')
    perf_cmp_store = find_art(perf_wf, 'store', 'cmp')

    from flagprof.workflow.receipts import store_states
    acc_sides = {}
    for side, sp in (('ref', acc_ref_store), ('cmp', acc_cmp_store)):
        runner = read(Path('job-accuracy/runs') / side / 'runner-outputs/runner.json')
        ident = runner['oracle_identity']
        require(ident['model_files']['model.safetensors'] == lock['model_sha256']
                and ident['inputs_sha256'] == lock['inputs_sha256']
                and ident['dtype'] == 'bfloat16' and runner['batch_size'] == 1,
                f'accuracy {side} identity mismatch')
        run_rec, = runner['runs']
        require(run_rec['forwards'] == 1 and len(run_rec['outputs']) == 1
                and all(o['finite'] and o['shape'] == [1, 1024] for o in run_rec['outputs']),
                f'accuracy {side} output check failed')
        attach, = store_states(str(sp))
        acc_sides[side] = dict(
            run_id=sp.name,
            dtype=ident['dtype'],
            flaggems=attach['effective_config']['flaggems'],
            include=attach['effective_config']['flaggems_include'],
            compiler=attach.get('compiler_identity') or ident.get('compiler'),
            jit=attach.get('compiler_execution') or {},
            output_sha256=[o['sha256'] for o in run_rec['outputs']],
            output_finite=[o['finite'] for o in run_rec['outputs']],
        )
    require(acc_sides['ref']['flaggems'] == 'off' and acc_sides['cmp']['flaggems'] == 'on'
            and acc_sides['cmp']['include'] == ['pow_tensor_scalar', 'add']
            and acc_sides['ref']['compiler']['provider'] == 'flagtree'
            and acc_sides['cmp']['compiler']['provider'] == 'flagtree'
            and (acc_sides['cmp']['jit'].get('run_calls') or 0) > 0,
            f'component activation check failed: {acc_sides}')

    stage('T05')
    require(acc_wf['schema'] == 'flagprof-workflow-summary/1' and acc_wf['status'] == 'complete'
            and acc_wf['exit_code'] == 0 and all(s['exit_code'] == 0 for s in acc_wf['steps']),
            'accuracy compare workflow failed')
    acc_ref_insp = read(find_art(acc_wf, 'inspection', 'ref'))
    acc_cmp_insp = read(find_art(acc_wf, 'inspection', 'cmp'))
    for side, doc in (('ref', acc_ref_insp), ('cmp', acc_cmp_insp)):
        require(doc['schema'] == 'inspect/2' and doc['run']['manifest_status'] == 'complete'
                and doc['tensor']['status'] == 'available' and doc['tensor']['verified_blobs'] >= 129,
                f'accuracy {side} inspect failed: {doc}')

    oracle_dir = Path('job-accuracy/compare-report')
    oracle_doc = read(oracle_dir / 'result.json')
    require(oracle_doc['schema'] == 'oracle-result/1'
            and oracle_doc['comparison_status'] in ('comparable', 'partial')
            and oracle_doc['blocking_fields'] == [],
            f'oracle status failed: {oracle_doc.get("comparison_status")}')
    panels = oracle_doc['results']
    layer_panel = panels['oracle.layer']
    first_panel = panels['oracle.first_divergence']
    op_panel = panels['oracle.op_sensitivity']

    alignment = layer_panel['coverage']['alignment']
    require(layer_panel['status'] == 'ok' and alignment['only_ref'] == 0 and alignment['only_cmp'] == 0
            and alignment['misaligned_shape'] == 0, f'layer alignment failed: {alignment}')
    layer_rows = layer_panel['data']
    block_rows = {r['scope']: compact_layer(r) for r in layer_rows if re.fullmatch(r'<root>\.layers\.\d+', r['scope'])}
    require(len(block_rows) == 28, f'expected 28 blocks, got {len(block_rows)}')
    final_out = compact_layer([r for r in layer_rows if r['scope'] == '<root>' and r['boundary'] == 'output'][0])
    first_rec = first_panel['data'][0]
    first_inequal = first_rec.get('first_inequal')
    require(first_inequal is not None and first_inequal.get('numeric_difference_observed') is True,
            'expected real BF16 component divergence')

    op_rows = op_panel['data']
    replay_statuses = Counter(r.get('replay_status') for r in op_rows)
    ready_rows = [r for r in op_rows if r.get('replay_status') == 'replay_ready']
    require(len(ready_rows) >= 4, f'expected >=4 replay_ready ops, got {len(ready_rows)}')
    softmax_key = next(r['call_key'] for r in ready_rows if 'aten::softmax.int' in r['call_key'])
    pow_candidates = [r for r in ready_rows if 'aten::pow.Tensor_Scalar' in r['call_key']]
    require(pow_candidates, f'no replay_ready aten::pow.Tensor_Scalar in {[r["call_key"] for r in ready_rows]}')
    pow_candidates.sort(key=lambda r: (bool(r.get('introduced')), float(r.get('max_abs') or 0.0)), reverse=True)
    pow_key = pow_candidates[0]['call_key']

    # Negative undeclared Oracle guard
    neg_oracle_dir = Path('negative-undeclared-oracle')
    cli('report', 'oracle', '--ref', str(acc_ref_store), '--cmp', str(acc_cmp_store), '--out', str(neg_oracle_dir))
    neg_oracle = read(neg_oracle_dir / 'result.json')
    neg_layer = neg_oracle['results']['oracle.layer']
    require(neg_oracle['comparison_status'] == 'not_comparable'
            and neg_layer.get('status') == 'unavailable'
            and len(neg_layer.get('data') or []) == 0
            and set(neg_oracle['blocking_fields']) >= {'flaggems', 'include'},
            f'negative oracle guard failed: {neg_oracle}')

    stage('T06')
    require(perf_wf['schema'] == 'flagprof-workflow-summary/1' and perf_wf['status'] == 'complete'
            and perf_wf['exit_code'] == 0 and all(s['exit_code'] == 0 for s in perf_wf['steps']),
            'perf compare workflow failed')
    perf_insp = {}
    for side in ('ref', 'cmp'):
        idoc = read(find_art(perf_wf, 'inspection', side))
        traces = idoc.get('traces', [])
        require(idoc['run']['manifest_status'] == 'complete'
                and traces and all(t['import_status'] == 'complete' and t['integrity'] == 'verified' for t in traces),
                f'perf {side} inspect failed')
        side_rep = read(Path(f'job-perf/runs/{side}/report/result.json'))
        dev_rows = (side_rep['results'].get('perf.device') or {}).get('data') or []
        dev_events = sum(row.get('events', 0) for row in dev_rows)
        require(dev_events > 0, f'perf {side} zero device events')
        side_runner = read(Path(f'job-perf/runs/{side}/runner-outputs/runner.json'))
        lats = side_runner['runs'][0].get('latencies_ns') or []
        perf_insp[side] = dict(
            run_id=idoc['run']['run_id'],
            device_events=dev_events,
            latencies_ms=[round(x / 1e6, 3) for x in lats],
            mean_ms=round(sum(lats) / len(lats) / 1e6, 3) if lats else None,
            output_sha256=[o['sha256'] for o in side_runner['runs'][0]['outputs']],
        )

    perf_comp_dir = Path('job-perf/compare-report')
    perf_comp_doc = read(perf_comp_dir / 'result.json')
    require(perf_comp_doc['schema'] == 'device-comparison/1'
            and len(perf_comp_doc['comparisons']) == 1
            and perf_comp_doc['comparisons'][0]['status'] == 'comparable'
            and {'flaggems', 'include'}.issubset(set(perf_comp_doc['declaration'].get('differences', []))),
            f'perf compare failed: {perf_comp_doc.get("comparisons")}')
    perf_mcomps = perf_comp_doc.get('metric_comparisons', [])
    require(any(m.get('comparison_status') == 'comparable' and m.get('delta') is not None for m in perf_mcomps),
            'perf compare missing comparable deltas')

    neg_decl = Path('negative-empty-declare.json')
    neg_decl.write_text(json.dumps({'differences': []}) + '\n')
    neg_perf_dir = Path('negative-undeclared-perf')
    cli('report', 'compare', '--reports', 'job-perf/runs/ref/report', 'job-perf/runs/cmp/report',
        '--declare', str(neg_decl), '--out', str(neg_perf_dir))
    neg_perf = read(neg_perf_dir / 'result.json')
    require(neg_perf['comparisons'][0]['status'] == 'not_comparable'
            and all(m.get('delta') is None for m in neg_perf.get('metric_comparisons', [])),
            f'negative perf compare guard failed: {neg_perf.get("comparisons")}')

    stage('T07')
    base_replay_yaml = oracle_dir / 'replay.yaml'
    require(base_replay_yaml.is_file(), 'missing auto-generated replay.yaml')
    replay_softmax = run_replay_case('softmax', base_replay_yaml, softmax_key,
                                     perf_ref_store, perf_cmp_store, expect_cmp_route=False)
    # Confirm softmax introduces zero error under both identical inputs
    for sk in ('ref', 'cmp'):
        require(replay_softmax['by_input_side'][sk]['digest_equal'] is True
                and replay_softmax['by_input_side'][sk]['max_abs'] == 0.0,
                f'softmax expected zero self-introduced error on {sk}: {replay_softmax}')

    stage('T08')
    replay_pow = run_replay_case('pow', base_replay_yaml, pow_key,
                                 perf_ref_store, perf_cmp_store, expect_cmp_route=True)

    stage('T09')
    # Delivery publish/verify/restore for accuracy Stores + replay-pow Stores
    arch_dir = Path('archive-accuracy-replay')
    rest_dir = Path('restored-accuracy-replay')
    cli('delivery', 'publish', str(acc_ref_store), str(acc_cmp_store),
        replay_pow['replay_stores']['ref'], replay_pow['replay_stores']['cmp'],
        '--out', str(arch_dir))
    arch_ver = json.loads(cli('delivery', 'verify', str(arch_dir)))
    require(arch_ver['status'] == 'verified' and arch_ver['files'] > 0, f'delivery verify failed: {arch_ver}')
    rest = json.loads(cli('delivery', 'restore', str(arch_dir), '--out', str(rest_dir)))
    by_run_id = {}
    for v in rest['mapping'].values():
        rp = Path(v)
        mf = rp / 'manifest.json'
        require(mf.is_file(), f'missing restored manifest.json in {rp}')
        by_run_id[read(mf)['run_id']] = rp
    r_acc_ref = by_run_id[acc_ref_store.name]
    r_acc_cmp = by_run_id[acc_cmp_store.name]
    r_rep_ref = by_run_id[Path(replay_pow['replay_stores']['ref']).name]
    r_rep_cmp = by_run_id[Path(replay_pow['replay_stores']['cmp']).name]

    restored_oracle_dir = Path('restored-oracle-replay-report')
    cli('report', 'oracle', '--ref', str(r_acc_ref), '--cmp', str(r_acc_cmp),
        '--replay-ref-run', str(r_rep_ref), '--replay-cmp-run', str(r_rep_cmp),
        '--declare', str(find_art(acc_wf, 'declaration')), '--out', str(restored_oracle_dir))
    rest_doc = read(restored_oracle_dir / 'result.json')
    require(rest_doc['results']['oracle.replay']['status'] == 'ok'
            and len(rest_doc['results']['oracle.replay']['data']) == 2
            and all(r['valid'] is True for r in rest_doc['results']['oracle.replay']['data'])
            and len(rest_doc['results']['oracle.layer']['data']) == len(layer_rows),
            'restored oracle+replay parity failed')

    html_checks = dict(
        accuracy_oracle=offline_html(oracle_dir),
        perf_compare=offline_html(perf_comp_dir),
        replay_softmax=offline_html(replay_softmax['report_dir']),
        replay_pow=offline_html(replay_pow['report_dir']),
        restored_oracle_replay=offline_html(restored_oracle_dir),
    )
    for name, src in (('accuracy_oracle', oracle_dir), ('perf_compare', perf_comp_dir),
                      ('replay_pow', Path(replay_pow['report_dir']))):
        redrawn = Path(f'redrawn-{name}')
        cli('report', 'render', '--source', str(src), '--out', str(redrawn))
        html_checks[f'{name}_redrawn'] = offline_html(redrawn)

    route_hits = Counter()
    for r in op_rows:
        rt = r.get('expected_route') or {}
        if isinstance(rt, dict) and rt.get('registered') and rt.get('impl'):
            route_hits[rt['impl']] += 1

    metrics = dict(
        phyid=int(die),
        device=dev_info,
        accuracy=dict(
            sides=acc_sides,
            ref_verified_blobs=acc_ref_insp['tensor']['verified_blobs'],
            cmp_verified_blobs=acc_cmp_insp['tensor']['verified_blobs'],
            comparison_status=oracle_doc['comparison_status'],
            layer_count=len(layer_rows),
            block_count=len(block_rows),
            block_rows=block_rows,
            first_divergence=first_inequal,
            final_output=final_out,
            op_scope='<root>.layers.9',
            op_count=len(op_rows),
            replay_status_counts=dict(replay_statuses),
            replay_ready_keys=[r['call_key'] for r in ready_rows],
            route_hits_op_scope=dict(route_hits),
            negative_undeclared=dict(
                status=neg_oracle['comparison_status'],
                blocking_fields=neg_oracle['blocking_fields'],
                layer_status=neg_layer.get('status'),
                layer_rows=len(neg_layer.get('data') or []),
            ),
        ),
        performance=dict(
            inspections=perf_insp,
            pair_status=perf_comp_doc['comparisons'][0]['status'],
            declaration=perf_comp_doc['declaration'],
            metric_comparisons=perf_mcomps,
            negative_undeclared=dict(
                status=neg_perf['comparisons'][0]['status'],
                reasons=neg_perf['comparisons'][0].get('reasons', []),
            ),
        ),
        replays=dict(
            softmax=replay_softmax,
            pow_tensor_scalar=replay_pow,
        ),
        archive=arch_ver,
        restored=dict(oracle_replay_status=rest_doc['results']['oracle.replay']['status'],
                      layers=len(rest_doc['results']['oracle.layer']['data'])),
        offline_html=html_checks,
    )
    Path('metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    verify(sys.argv[1])
