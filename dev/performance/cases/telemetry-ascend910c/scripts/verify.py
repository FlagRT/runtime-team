"""Verify F05 host DCMI full telemetry + container DSMI contrast + cross-container correlation + archive."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def offline_html(folder, filename, *, min_sections=1):
    folder = Path(folder)
    path = folder / filename
    require(path.is_file(), f'missing {path}')
    text = path.read_text(encoding='utf-8')
    require('id="report-config"' in text and '</html>' in text, f'incomplete HTML {path}')
    config = json.loads(re.search(r'<script id="report-config" type="application/json">(.*?)</script>',
                                  text, re.S)[1])
    require(config['meta']['schema'] == 'flagprof-result-view/1', f'bad HTML schema in {path}')
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith('data:') or (not src.startswith('/') and '..' not in src
                and (folder / src).is_file()), f'external/missing asset {src} in {path}')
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
    require(len(sections) >= min_sections, f'HTML sections too few in {path}: {list(sections)}')
    return {k: len(v) for k, v in sections.items()}


def verify(work_dir, die, flagperf_py_path):
    work = Path(work_dir)
    shared = work / 'shared'
    stage_file = work / 'stage'

    def set_stage(name):
        stage_file.write_text(name)

    fp_env = dict(os.environ, PYTHONPATH=str(flagperf_py_path))

    def cli(*args):
        return subprocess.check_output([sys.executable, '-B', '-S', '-m', 'flagprof', *args], env=fp_env)

    set_stage('T04')
    host_check = read(work / 'host-telemetry-check.json')
    cont_check = read(shared / 'container-telemetry-check.json')
    require(host_check['ok'] is True and host_check['source'] == 'dcmi'
            and len(host_check['metrics']) >= 17,
            f'host DCMI telemetry check failed: {host_check}')
    host_metric_names = {m['name'] for m in host_check['metrics']}
    required_host_metrics = {
        'memory.used', 'memory.total', 'temperature.memory', 'temperature.chip',
        'ascend.aic.activity', 'ascend.aiv.activity', 'ascend.aicore.activity', 'ascend.npu.activity',
        'ascend.cube.activity', 'ascend.hbm.activity', 'ascend.aicpu.activity',
        'clock.compute', 'clock.memory', 'clock.compute.max',
        'ascend.health', 'ascend.clock.reasons', 'power.draw',
    }
    require(required_host_metrics <= host_metric_names,
            f'missing host DCMI metrics: {required_host_metrics - host_metric_names}')
    card_entities = [e['entity'] for e in host_check['entities'] if e['entity'].startswith('card:')]
    require(len(card_entities) == 1, f'expected 1 card power domain, got {card_entities}')
    card_entity = card_entities[0]

    require(cont_check['ok'] is True and cont_check['source'] == 'dsmi'
            and {'memory.used', 'memory.total', 'temperature.chip', 'ascend.health', 'ascend.aicore.activity'}
            <= {m['name'] for m in cont_check['metrics']}
            and 'power.draw' in cont_check.get('unavailable', {})
            and 'process.device_memory' in cont_check.get('unavailable', {}),
            f'container DSMI contrast failed: {cont_check}')

    set_stage('T05')
    workflow = read(shared / 'workflow.json')
    require(workflow['schema'] == 'flagprof-workflow-summary/1' and workflow['status'] == 'complete'
            and workflow['exit_code'] == 0 and all(s['exit_code'] == 0 for s in workflow['steps']),
            f'workflow failed: {workflow}')
    session = read(shared / 'node/session.json')
    require(session['status'] == 'stopped' and session['inventory']['source'] == 'dcmi'
            and not session.get('gaps'), f'watch session failed: status={session.get("status")} gaps={session.get("gaps")}')
    sampling_path = shared / 'node/telemetry-sampling.json'
    require(sampling_path.is_file(), 'missing telemetry-sampling.json calibration record')
    sampling_cal = read(sampling_path)

    store_in_container = next(a['path'] for a in workflow['artifacts'] if a['type'] == 'store')
    store_on_host = Path(store_in_container.replace('/workspace/shared', str(shared)))
    require((store_on_host / 'manifest.json').is_file() and (store_on_host / 'monitor-ref.json').is_file(),
            f'missing store or monitor-ref.json at {store_on_host}')

    # Verify runner outputs & model identity
    lock = read(work / 'telemetry/versions.json')
    runner = read(shared / 'job/runner-outputs/runner.json')
    ident = runner['oracle_identity']
    require(ident['model_files']['model.safetensors'] == lock['model_sha256'], 'model sha256 mismatch')
    run_rec, = runner['runs']
    require(runner['batch_size'] == 4 and run_rec['warmup'] == 3 and run_rec['forwards'] == 40
            and len(run_rec['outputs']) == 40 and all(o['finite'] and o['shape'] == [4, 1024] for o in run_rec['outputs']),
            'runner output check failed')

    set_stage('T06')
    node_report_dir = shared / 'node-report'
    task_report_dir = shared / 'task-report'
    cli('report', str(shared / 'node'), '--out', str(node_report_dir))
    cli('report', str(store_on_host), '--out', str(task_report_dir))

    node = read(node_report_dir / 'result.json')
    require(node['status'] == 'stopped' and node['raw_counter_events'] > 0 and not node['gaps'],
            f'node report incomplete: status={node.get("status")} events={node.get("raw_counter_events")}')

    chip_entity = f'chip:{die}'
    series_by_key = {}
    for s in node['series']:
        series_by_key[(s['entity'], s['metric'])] = dict(
            valid=s['valid'], missing=s['missing'], minimum=s['minimum'], maximum=s['maximum'], unit=s['unit'])

    chip_metrics = {m: v for (e, m), v in series_by_key.items() if e == chip_entity}
    card_metrics = {m: v for (e, m), v in series_by_key.items() if e == card_entity}
    host_metrics = {m: v for (e, m), v in series_by_key.items() if e.startswith('host:')}
    proc_cpu_rows = [(e, m, v) for (e, m), v in series_by_key.items() if e.startswith('proc:') and '/' not in e]
    proc_dev_rows = [(e, m, v) for (e, m), v in series_by_key.items() if e.startswith('proc:') and e.endswith('/' + chip_entity)]

    for req_m in ('memory.used', 'memory.total', 'temperature.chip', 'temperature.memory',
                  'ascend.aicore.activity', 'ascend.aiv.activity', 'ascend.npu.activity',
                  'ascend.aic.activity', 'ascend.cube.activity', 'ascend.hbm.activity', 'ascend.aicpu.activity',
                  'clock.compute', 'clock.memory', 'clock.compute.max',
                  'ascend.health', 'ascend.error.count', 'process.count', 'ascend.clock.reasons'):
        require(req_m in chip_metrics and chip_metrics[req_m]['valid'] > 0,
                f'missing valid chip metric {req_m}: {chip_metrics.get(req_m)}')

    mem_used = chip_metrics['memory.used']
    require(mem_used['maximum'] - mem_used['minimum'] >= 512 * 1024 * 1024,
            f'HBM did not reflect real Qwen3 load: {mem_used}')
    require(chip_metrics['clock.compute']['maximum'] > chip_metrics['clock.compute']['minimum'],
            f'clock.compute did not boost under load: {chip_metrics["clock.compute"]}')
    require(chip_metrics['ascend.aicore.activity']['maximum'] > 0
            and chip_metrics['ascend.npu.activity']['maximum'] > 0
            and chip_metrics['process.count']['maximum'] >= 1
            and chip_metrics['ascend.health']['maximum'] == 0
            and chip_metrics['ascend.error.count']['maximum'] == 0,
            f'chip activity/health checks failed: {chip_metrics}')

    require('power.draw' in card_metrics and card_metrics['power.draw']['valid'] > 0
            and card_metrics['power.draw']['maximum'] > card_metrics['power.draw']['minimum'] > 0,
            f'board power.draw check failed: {card_metrics}')
    require('host.memory.available' in host_metrics and host_metrics['host.memory.available']['valid'] > 0,
            f'host.memory.available missing: {host_metrics}')

    proc_cpu = {m: v for _, m, v in proc_cpu_rows}
    proc_dev = {m: v for _, m, v in proc_dev_rows}
    require(proc_cpu.get('process.cpu', {}).get('valid', 0) > 0
            and proc_cpu.get('process.rss', {}).get('valid', 0) > 0,
            f'process cpu/rss missing: {proc_cpu_rows}')
    require(proc_dev.get('process.device_memory', {}).get('valid', 0) > 0
            and proc_dev['process.device_memory']['maximum'] >= 512 * 1024 * 1024,
            f'cross-container process.device_memory missing or too small: {proc_dev_rows}')

    set_stage('T07')
    task = read(task_report_dir / 'result.json')
    res_panel = task['results'].get('resource') or {}
    require(res_panel.get('status') == 'ok', f'task resource panel status={res_panel.get("status")}')
    require((task['results'].get('perf.layer') or {}).get('status') == 'ok', 'task perf.layer panel not ok')
    require((task['results'].get('perf.timeline') or {}).get('status') == 'ok', 'task perf.timeline panel not ok')
    res_cov = res_panel.get('coverage') or {}
    mapped_devs = (res_cov.get('reference') or {}).get('devices') or []
    require(any(d.get('status') == 'available' and d.get('phyid') == int(die) and d.get('logical_device') == 'npu:0'
                for d in mapped_devs), f'task device mapping mismatch: {mapped_devs}')
    res_rows = res_panel.get('data') or []
    require(len(res_rows) > 0, 'empty resource panel rows')

    set_stage('T08')
    archive_dir = work / 'archive-telemetry'
    restored_dir = work / 'restored-telemetry'
    restored_report_dir = work / 'restored-task-report'
    cli('delivery', 'publish', str(store_on_host), '--out', str(archive_dir))
    arch_ver = json.loads(cli('delivery', 'verify', str(archive_dir)))
    require(arch_ver['status'] == 'verified' and arch_ver['files'] > 0, f'delivery verify failed: {arch_ver}')
    rest = json.loads(cli('delivery', 'restore', str(archive_dir), '--out', str(restored_dir)))
    restored_run = rest['mapping'].get('run') or str(Path(rest['mapping']['monitor-reference']).parent)
    cli('report', restored_run, '--out', str(restored_report_dir))
    rest_task = read(restored_report_dir / 'result.json')
    rest_res = rest_task['results'].get('resource') or {}
    require(rest_res.get('status') == 'ok' and len(rest_res.get('data') or []) == len(res_rows),
            f'restored task resource panel mismatch: {rest_res.get("status")}')

    redrawn_task = work / 'redrawn-task-report'
    cli('report', 'render', '--source', str(task_report_dir), '--out', str(redrawn_task))
    html_checks = dict(
        node=offline_html(node_report_dir, 'index.html'),
        task=offline_html(task_report_dir, 'report.html'),
        task_redrawn=offline_html(redrawn_task, 'report.html'),
    )

    metrics = dict(
        phyid=int(die),
        card_entity=card_entity,
        device=read(shared / 'device.json'),
        host_telemetry_check=dict(
            source=host_check['source'],
            driver_version=host_check.get('driver_version'),
            metric_count=len(host_check['metrics']),
            entities=host_check['entities'],
            unavailable=host_check.get('unavailable'),
        ),
        container_telemetry_check=dict(
            source=cont_check['source'],
            metric_count=len(cont_check['metrics']),
            metrics=[m['name'] for m in cont_check['metrics']],
            unavailable=cont_check.get('unavailable'),
        ),
        node_session=dict(
            session_id=node['session_id'],
            status=node['status'],
            source=session['inventory']['source'],
            effective_interval_ms=session['inventory'].get('effective_interval_ms'),
            minimum_interval_ms=session['inventory'].get('minimum_interval_ms'),
            raw_counter_events=node['raw_counter_events'],
            gaps=node['gaps'],
            capability_missing=node.get('capability_missing'),
            sampling_calibration=sampling_cal,
        ),
        series=dict(
            chip=chip_metrics,
            card=card_metrics,
            host=host_metrics,
            process_cpu=proc_cpu,
            process_device=proc_dev,
            process_entity=proc_cpu_rows[0][0] if proc_cpu_rows else None,
        ),
        task=dict(
            run_id=store_on_host.name,
            batch_size=runner['batch_size'],
            warmup=run_rec['warmup'],
            forwards=run_rec['forwards'],
            panels={k: v.get('status') for k, v in task['results'].items()},
            resource_row_count=len(res_rows),
            resource_summary=res_cov.get('summary') or res_cov.get('energy') or {},
            device_mapping=mapped_devs,
        ),
        archive=arch_ver,
        restored=dict(status=rest_res.get('status'), resource_rows=len(rest_res.get('data') or [])),
        offline_html=html_checks,
    )
    (work / 'metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')
    return metrics


if __name__ == '__main__':
    verify(sys.argv[1], int(sys.argv[2]), sys.argv[3])
