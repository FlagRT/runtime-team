"""Check the actual FlagPerf receipts, portable Store and offline HTML."""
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


def inspect(doc):
    require(doc['schema'] == 'inspect/2' and doc['run']['manifest_status'] == 'complete'
            and doc['traces'] and all(t['import_status'] == 'complete' and t['integrity'] == 'verified'
                                      and t['vendor'] == 'ascend' for t in doc['traces']), 'trace integrity')
    return [t['sha256'] for t in doc['traces']]


def offline(folder, totals, top, layers):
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
    actual, = [r['value'] for r in rows['perf.device.quality'] if r['field'] == 'totals']
    for key in ('events', 'valid_durations', 'linked', 'native_owned', 'device_work_ns'):
        require(int(actual[key]) == totals[key], 'HTML mismatch: ' + key)
    require(any(all(str(row[k]) == str(top[k]) for k in top) for row in rows['perf.device']), 'hotspot')
    for name, layer in layers.items():
        require(any(row['name'] == name and int(row['device_events']) == layer['device_events']
                    for row in rows['perf.layer']), 'HTML layer ' + name)


def verify(mode):
    stage('T04')
    summary = read('job/summary.json')
    paths = {row['type']: Path(row['path']) for row in summary['artifacts']}
    runner = read(paths['runner'])
    ident = runner['oracle_identity']
    lock = read('versions.json')
    require(ident['model_files']['model.safetensors'] == lock['model_sha256']
            and ident['inputs_sha256'] == lock['inputs_sha256'], 'model/input identity')
    run, = runner['runs']
    cfg = read(paths['config'])
    require(read(paths['input']) == 'FlagPerf inference quickstart sample.' and runner['batch_size'] == 1
            and runner['model'] == '/workspace/models/Qwen3-Embedding-0.6B'
            and ident['dtype'] == 'bfloat16' and ident['device'] == 'npu:0'
            and cfg['hardware']['nproc'] == 1 and cfg['runner']['warmup'] == 0
            and run['forwards'] == len(run['outputs']) == 3
            and all(o['finite'] and o['shape'] == [1, 1024] for o in run['outputs']), 'embedding')
    stage('T05')
    require(summary['schema'] == 'flagprof-workflow-summary/1' and summary['status'] == 'complete'
            and summary['exit_code'] == 0 and cfg['profile']['preset'] == 'perf'
            and [s['id'] for s in summary['steps']] == ['record', 'inspect', 'report']
            and all(s['exit_code'] == 0 for s in summary['steps']), 'workflow')
    for base in ('store', 'capture'):
        receipt = read(paths[base] / 'record-status.json')
        require(receipt['status'] == receipt['import_completion'] == 'complete'
                and receipt['exit_code'] == 0, base)
    stage('T06')
    source = read(paths['inspection'])
    traces = inspect(source)
    store = str(paths['store'])
    cli('delivery', 'publish', store, '--out', 'archive')
    archive = json.loads(cli('delivery', 'verify', 'archive'))
    require(archive['status'] == 'verified', 'archive')
    restored = json.loads(cli('delivery', 'restore', 'archive', '--out', 'restored'))
    mapping = restored['mapping']
    copy = mapping['run']
    check = json.loads(cli('inspect', copy, '--verify', '--json'))
    require(inspect(check) == traces and source['run']['run_id'] == check['run']['run_id'], 'restored traces')
    Path('restored-inspect.json').write_text(json.dumps(check))
    stage('T07')
    report = read(paths['result'])
    panels = report['results']
    device = panels['perf.device']
    coverage = device['coverage']
    totals = coverage['totals']
    groups = coverage['groups']
    require(report['schema'] == 'p1-result/1' and device['status'] in ('ok', 'partial')
            and totals['device_work_ns'] > 0 and totals['valid_durations'] > 0
            and totals['events'] == source['count'] and {g['dev'] for g in groups} == {0}
            and any(g['category'] == 'compute' and g['device_work_ns'] > 0 for g in groups)
            and all(sum(g[k] for g in groups) == totals[k] for k in
                    ('events', 'valid_durations', 'device_work_ns')), 'device totals')
    missing = Counter()
    for g in groups:
        if g['link_status'] != 'linked':
            missing[g['link_reason']] += g['events']
    require(sum(missing.values()) == totals['events'] - totals['linked'], 'link reasons')
    layers = {r['name']: {k: r[k] for k in ('device_events', 'device_work_ns')}
              for r in panels['perf.layer']['data'] if re.fullmatch(r'<root>\.layers\.\d+', r['name'])}
    top = [{k: r[k] for k in ('name', 'events', 'device_work_ns', 'link_status')}
           for r in device['data'][:3]]
    stage('T08')
    offline(paths['report'].parent, totals, top[0], layers)
    cli('report', 'render', '--source', str(paths['report'].parent), '--out', 'redrawn')
    offline(Path('redrawn'), totals, top[0], layers)
    route = panels['route.coverage']['coverage']
    from flagprof.workflow.receipts import store_states
    attach, = store_states(store)
    compiler = attach['compiler_identity'] or ident['compiler']
    jit = attach['compiler_execution'] or {}
    effective = attach['effective_config']
    extra = {}
    if mode == 'components':
        stage('T10')
        extra['torch_fl_probe'] = read('torch-fl.json')
        hits = Counter()
        reasons = Counter()
        for row in panels['route.coverage']['data']:
            if row['route_decision'] == 'hit':
                hits[row['impl']] += row['calls']
            else:
                reasons[row['reason']] += row['calls']
        extra.update(hits=hits, route_reasons=reasons,
                     gems_sha256=attach['flaggems_identity']['source_sha256'])
        require(set(hits) == {'mul', 'rsqrt'} and sum(hits.values()) == route['hit']
                and sum(reasons.values()) + route['hit'] == route['calls']
                and route['error'] == route['route_table_mismatch'] == 0, 'FlagGems route table')
        require(extra['torch_fl_probe']['origin'] == 'torch_fl_shim' and not extra['torch_fl_probe']['profiler']
                and compiler['provider'] == 'flagtree' and jit['run_calls'] > 0 and route['hit'] > 0
                and effective['flaggems'] == 'on' and effective['flaggems_include'] == ['mul', 'rsqrt'],
                'component activation')
    else:
        require(effective['flaggems'] == 'off' and compiler['provider'] == 'vendor', 'native path')
    return dict(run_id=source['run']['run_id'], device=read('device.json'), traces=traces,
                archive=archive, restored='verified', offline='original+redrawn', forwards=run['forwards'],
                inputs_sha256=ident['inputs_sha256'], model_files=ident['model_files'],
                config_sha256=hashlib.sha256(Path(mode + '.yaml').read_bytes()).hexdigest(),
                output_sha256=[o['sha256'] for o in run['outputs']], compiler=compiler, jit=jit,
                flaggems=effective['flaggems'], include=effective['flaggems_include'],
                route={k: route.get(k) for k in ('calls', 'hit', 'fallback', 'error', 'excluded', 'route_table_mismatch')},
                capture_loss=source['run']['capture_loss'], panel=device['status'], totals=totals,
                missing=missing, hotspots=top, layers=layers, **extra)


if __name__ == '__main__':
    Path('metrics.json').write_text(json.dumps(verify(sys.argv[1]), indent=2))
