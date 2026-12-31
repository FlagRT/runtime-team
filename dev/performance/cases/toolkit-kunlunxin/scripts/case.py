"""B2: XRE/XBLAS Toolkit with independent repeats and the native P800 monitor."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '_kunlunxin'))
from bench import EVIDENCE, base, files, native_summary, positive, prepare, read, released, require, write
from bench_reports import attachments, inventory
from bench_scratch import TransferError, result_artifacts


def arguments(ctx, name):
    args = ['toolkit', 'run', '--physical-device-ids', ','.join(map(str, ctx.cards)),
            '--compute-monitor', 'on', '--data-movement-monitor', 'on',
            '--result-root', ctx.work / 'results' / name, '--command-timeout', '600']
    if name == 'smoke':
        return args + ['--smoke', '--repeat', '1', '--case', 'computation-FP32',
                       '--case', 'interconnect-P2P_intraserver', '--timeout', '900']
    return args + ['--repeat', '5', '--minimum-seconds', '15', '--warmup', '5', '--samples', '50',
                   '--timeout', '14400']


def target_ok(target, settings):
    if (target.get('measurement_status') != 'passed' or target.get('diagnosis_status') != 'passed'
            or len(target.get('commands', [])) != 1 or target['commands'][0]['returncode'] != 0):
        return False
    metrics = target.get('metrics', [])
    window = target.get('measurement_window', {})
    if target['point']['mode'] == 'capacity-query':
        # A free, idle P800 can report zero used MiB.
        return (window.get('role') == 'capacity-query' and len(metrics) == 3
                and all(m['source_kind'] == 'xpu-smi' and m['unit'] == 'MiB' and m['value'] >= 0 for m in metrics)
                and {m['field'] for m in metrics} == {'Memory Usage/' + x + '_memory_mib' for x in ('total','used','free')}
                and positive(next(m['value'] for m in metrics if m['field'].endswith('total_memory_mib'))))
    return (window.get('role') == 'measurement'
            and window['finished_monotonic_s'] - window['started_monotonic_s'] >= settings['minimum_seconds']
            and len(metrics) == 1 and positive(metrics[0].get('value')) and metrics[0]['correctness'] is True
            and positive(metrics[0]['checked_values']) and metrics[0]['sample_count'] >= settings['samples'])


def monitored(target):
    if target.get('monitoring_status') != 'passed':
        return False
    if target.get('point', {}).get('mode') == 'capacity-query':
        return bool(target.get('monitor_scope'))
    counts = target.get('monitor_sample_counts', {})
    return (bool(counts) and set(counts) == {str(b['host_physical_id']) for b in target['bindings']}
            and min(counts.values()) >= 10 and target.get('invalid_monitor_samples') == 0)


def groups(cases, repeat):
    # Match report.py: sample standard deviation over independent processes.
    rows = defaultdict(list)
    for case, record in cases.items():
        for target in record['targets']:
            for m in target['metrics']:
                key = case, json.dumps(target['point'], sort_keys=True), m['field'], m['unit']
                rows[key].append(m['value'])
    result = []
    for (case, point, field, unit), values in sorted(rows.items()):
        mean = statistics.mean(values)
        cv = statistics.stdev(values) / mean if len(values) >= 2 and mean else None
        state = 'incomplete' if len(values) != repeat else 'unstable' if cv is not None and cv > .05 else 'stable-observed'
        result.append(dict(case=case, point=json.loads(point), field=field, unit=unit, values=values,
                           median=statistics.median(values), cv=cv, status=state))
    return result


def assess(ctx, name, plan, rc, artifacts, limits):
    from toolkits._common.kunlunxin.P800.contract import case_points
    from toolkits._common.kunlunxin.P800.evidence import validate_index

    summaries = list((ctx.work / 'results' / name).glob('*/summary.json'))
    require(len(summaries) == 1, f'{name}: no unique Toolkit summary, see {name}.log')
    root = summaries[0].parent
    s = native_summary(root, name)
    evidence = root / 'toolkit-evidence'
    manifest = read(evidence / 'manifest.json')
    cases = manifest['cases']
    settings = plan['settings']
    repeat = plan['repeat_count']
    report = s.get('report_generation', {})
    linked, attachment_issues = attachments(ctx.work, root, [root / 'report.md', root / 'report_monitor.md'],
                                            toolkit=report)
    artifacts.extend(linked)
    if attachment_issues:
        limits.append(f"B2 {name} 报告附件核验异常。{'，'.join(attachment_issues[:5])}")
    paths = [root / 'summary.json', root / 'report.md', root / 'report_monitor.md', root / 'cleanup.json',
             root / 'sha256-index.json', evidence / 'manifest.json', evidence / 'diagnostics/coverage.json',
             evidence / 'monitor/summary.json', evidence / 'monitor/samples.raw.jsonl', evidence / 'monitor/samples.jsonl']
    found = files(ctx.work, *paths)
    artifacts.extend(found)
    artifacts.extend(files(ctx.work, ctx.work / f'{name}.log', ctx.work / f'{name}-owners.jsonl',
                           root / 'container-logs.json', evidence / 'build/compile.stderr'))
    issues = validate_index(root)
    checks = dict(cleanup=released(root, s), integrity=not issues, reports=report.get('status') == 'passed'
                  and len(found) == len(paths) and not attachment_issues,
                  cases=set(cases) == set(plan['cases']), identity=s['run_id'] == manifest['run_id'],
                  measurement=rc in (0, 2) and s.get('measurement_status') == 'passed'
                  and s.get('diagnosis_status') == 'passed' and s.get('status') in ('passed', 'partial'))
    result = {k: s.get(k) for k in ('status', 'measurement_status', 'diagnosis_status', 'monitoring_status',
                                     'qualification_status', 'failure_stage', 'error', 'run_id')}
    result.update(returncode=rc, svg_count=sum(path.endswith('.svg') for path in linked),
                  index_errors=issues[:5], attachment_errors=attachment_issues[:5], cases={})
    for case, record in cases.items():
        targets = record['targets']
        expected = case_points(case, ctx.cards, settings['payload_bytes'], settings['p2p_payload_bytes'])
        want = Counter((json.dumps(p, sort_keys=True), n) for p in expected for n in range(1, repeat + 1))
        got = Counter((json.dumps(t.get('point'), sort_keys=True), t.get('repetition')) for t in targets)
        measured = sum(target_ok(t, settings) for t in targets)
        observed = sum(monitored(t) for t in targets)
        checks[case + '.coverage'] = want == got and len(targets) == plan['point_counts'][case] == measured
        if name == 'full':
            checks[case + '.monitor'] = observed == len(targets) and record.get('monitoring_status') == 'passed'
        result['cases'][case] = dict(status=record.get('status'), targets=len(targets), valid=measured,
                                     observed=observed, expected=plan['point_counts'][case])
    if name == 'full':
        checks['monitor'] = s.get('monitoring_status') == 'passed'
        data = groups(cases, repeat)
        write(ctx.work / 'toolkit-repeats.json', data)
        artifacts.append('toolkit-repeats.json')
        checks['repeats'] = len(data) == 101 and all(len(row['values']) == 5 for row in data)
        result['repeat_groups'] = dict(Counter(row['status'] for row in data))
        result['logical_points'] = sum(plan['logical_point_counts'].values())
        result['measured_targets'] = sum(c['valid'] for c in result['cases'].values())
        result['observed_targets'] = sum(c['observed'] for c in result['cases'].values())
    if s.get('status') != 'passed' or not all(checks.values()):
        limits.append(f"B2 {name} 原判 {s.get('status')}，监控 {s.get('monitoring_status')}。{s.get('error', '')}")
    return {name + '.' + key: value for key, value in checks.items()}, result


def run(ctx):
    require(len(ctx.cards) == 2, 'B2 requires two physical devices')
    repo = prepare(ctx)
    sys.path.insert(0, str(repo / 'base'))
    artifacts, checks, results = EVIDENCE.copy(), {}, {}
    limits = ['B2 采用原生 XRE/XBLAS 判据与逐卡健康观测。容量为静态查询，保留产品定级原判。']
    for name in ('smoke', 'full'):
        args = arguments(ctx, name)
        plan = base(ctx, name, args, plan=True)
        require(not plan['permissions']['allow_busy_devices'] and plan['permissions']['network'] == 'none'
                and not plan['permissions']['privileged_root'], 'Unexpected P800 permission settings')
        if name == 'full':
            require(len(plan['cases']) == 12 and sum(plan['logical_point_counts'].values()) == 97
                    and sum(plan['point_counts'].values()) == 485, 'Unexpected two-card Toolkit matrix')
        try:
            rc = base(ctx, name, args)
        except TransferError as exc:
            checks[name + '.transfer'] = False
            limits.append(str(exc))
            break
        case_checks, results[name] = assess(ctx, name, plan, rc, artifacts, limits)
        checks.update(case_checks)
        write(ctx.work / 'toolkit-results.json', results)
        if name == 'smoke' and not all(case_checks.values()):
            limits.append('短测未通过，未启动长时测量。')
            break
    checks['full_matrix'] = 'full' in results
    artifacts.extend(files(ctx.work, ctx.work / 'toolkit-results.json'))
    return dict(checks=checks, metrics=results, artifacts=inventory(ctx.work, result_artifacts(ctx.work, artifacts), limits),
                limitations=limits)
