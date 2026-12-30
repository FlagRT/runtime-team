"""B1: native P800, one functional pass through the registered single-host cases."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
import socket

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '_kunlunxin'))
from bench import EVIDENCE, base, digest, files, native_summary, output, positive, prepare, read, released, require, uuid, write
from bench_reports import attachments, inventory
from bench_scratch import TransferError, result_artifacts

SINGLE = ('computation-FP32', 'computation-FP16', 'computation-BF16', 'computation-INT8',
          'interconnect-h2d', 'interconnect-d2h', 'main_memory-bandwidth', 'main_memory-capacity')
COMM = ('interconnect-MPI_intraserver', 'interconnect-P2P_intraserver')
SKIPPED = ('computation-FP64', 'computation-TF32', 'computation-FP8',
           'interconnect-MPI_interserver', 'interconnect-P2P_interserver')
BRIDGE = 'flagperf-p800-internal'


def arguments(ctx, name, window):
    count = 2 if name in COMM else 1
    args = ['benchmark', 'preflight' if name == 'identity' else 'run',
            '--physical-device-ids', ','.join(map(str, ctx.cards[:count])), '--monitor', 'on',
            '--timeout', '120' if name == 'identity' else '600', '--result-dir', ctx.work / 'results' / name,
            '--reservation-end', window['end'], '--reservation-reference', window['reference']]
    if name != 'identity':
        case = SINGLE[0] if name == 'smoke' else name
        args += ['--case', case + ':P800', '--nproc-per-node', str(count)]
        if name == 'smoke':
            args += ['--case-config', 'base/benchmarks/computation-FP32/kunlunxin/P800/case_config.smoke.yaml']
        if name == 'main_memory-capacity':
            args.append('--allow-high-risk-case')
    return args


def monitor(root, row):
    path = root / 'benchmark-monitor'
    if not (path / 'summary.json').is_file():
        return False
    summary = read(path / 'summary.json')
    row['sample_counts'] = summary.get('primary_sample_counts_by_target')
    row['monitor_reasons'] = summary.get('reasons')
    return (summary.get('status') == row.get('monitoring_status') in ('passed', 'partial')
            and summary.get('total_sample_commands', 0) > 0 and bool(summary.get('workload_windows'))
            and all((path / file).is_file() and (path / file).stat().st_size
                    and digest(path / file) == summary.get(key, {}).get('sha256')
                    for file, key in [('samples.jsonl', 'parsed_samples'), ('samples.raw.jsonl', 'raw_samples')]))


def metric_gate(result, ranks):
    metrics = result.get('metrics', [])
    return (result.get('status') == 'passed' and result.get('missing_ranks') == []
            and result.get('observed_ranks') == list(range(ranks)) and len(metrics) == ranks
            and all(m.get('rank') == rank and m.get('status') == 'passed'
                    and m.get('metric') and m.get('unit') and positive(m.get('value'))
                    and positive(m.get('elapsed_seconds')) for rank, m in enumerate(metrics)))


def judge(ctx, name, rc, checks, records, artifacts, limits):
    root = ctx.work / 'results' / name
    s = native_summary(root, name)
    row = records[name] = {'returncode': rc, **{k: s[k] for k in (
        'status', 'execution_status', 'measurement_status', 'correctness_status', 'measurement_evidence_status',
        'monitoring_status', 'failure_stage', 'error', 'finalization_error', 'skip_reason', 'health_status',
        'qualification_error', 'performance_qualification', 'resource_scope') if k in s}}
    reports = [root / 'report.md'] + ([] if name == 'identity' else [root / 'report_monitor.md'])
    linked, issues = attachments(ctx.work, root, reports)
    artifacts.extend(linked)
    if issues:
        limits.append(f"{name} 报告附件核验异常。{'，'.join(issues[:5])}")
    checks[name + '.reports'] = not issues and 'report_error' not in s
    artifacts.extend(files(ctx.work, root / 'summary.json', root / 'benchmark-result.json',
                           root / 'cleanup.json', root / 'artifacts/probe.json', root / 'benchmark-monitor/summary.json',
                           root / 'benchmark-monitor/samples.raw.jsonl', root / 'benchmark-monitor/samples.jsonl',
                           root / 'host-preflight/summary.json', root / 'host-postflight/summary.json',
                           *sorted((root / 'artifacts').glob('*-rank-*.json')),
                           ctx.work / f'{name}.log', ctx.work / f'{name}-owners.jsonl', root / 'container-logs.json'))
    if name in SKIPPED:
        result = read(root / 'benchmark-result.json')
        checks[name + '.skipped'] = (rc == 0 and s.get('status') == result.get('status') == 'skipped'
                                     and bool(s.get('skip_reason')) and s['skip_reason'] == result.get('skip_reason')
                                     and s.get('measurement_status') == 'not-run' and result.get('metrics') == []
                                     and not (root / 'lease.json').exists())
        return True
    clean = checks[name + '.cleanup'] = released(root, s)
    ranks = 2 if name in COMM else 1
    ok = rc in (0, 2) and s.get('status') in ('passed', 'partial')
    if ok:
        probe = read(root / 'artifacts/probe.json')
        observed = read(root / 'artifacts/runtime-bindings.json')['observed_uuids']
        ok = (probe.get('status') == 'passed' and probe.get('tensor_readback') == [1.0] * 4
              and sorted(map(uuid, observed)) == sorted(map(uuid, ctx.uuids[:ranks])))
    checks[name + '.identity'] = ok
    if name != 'identity':
        result = read(root / 'benchmark-result.json')
        row['metrics'] = [{k: m.get(k) for k in ('rank', 'metric', 'value', 'unit', 'elapsed_seconds', 'mode')}
                          for m in result.get('metrics', [])]
        checks[name + '.measurement'] = (ok and metric_gate(result, ranks)
              and all(s.get(k) == 'passed' for k in ('execution_status', 'measurement_status',
                                                      'correctness_status', 'measurement_evidence_status'))
              and s.get('resource_scope') == 'selected-card-idle-at-preflight' and s.get('health_status') != 'degraded')
        checks[name + '.monitor_evidence'] = monitor(root, row)
        charts = [path for path in linked if path.endswith('.svg')]
        row['monitor_svg'] = any(p.endswith('/benchmark-monitor-usage.svg') for p in charts)
        checks[name + '.charts'] = (any('/benchmark-rank-' in p for p in charts)
                                     and (row['monitor_svg'] or (s.get('monitoring_status') == 'partial'
                                          and not any((row.get('sample_counts') or {}).values()))))
        if name == 'main_memory-capacity':
            path = root / 'artifacts/correctness-rank-0.json'
            record = read(path) if path.is_file() else {}
            artifacts.extend(files(ctx.work, path))
            row['capacity'] = {k: record.get(k) for k in ('held_mib', 'free_before_mib', 'free_after_mib', 'release_verified')}
            row['capacity']['oom_count'] = len(record.get('oom_errors', []))
            checks[name + '.oom'] = row['capacity']['oom_count'] > 0
            clean = checks[name + '.release'] = (clean and record.get('released') is True
                    and record.get('release_verified') is True and positive(record.get('held_mib'))
                    and record['free_after_bytes'] * 100 >= record['free_before_mib'] * (1 << 20) * 95)
    if s.get('status') != 'passed':
        reason = s.get('error') or s.get('qualification_error') or ', '.join(row.get('monitor_reasons') or [])
        limits.append(f"{name} 原判 {s.get('status')}，监控 {s.get('monitoring_status')}。{reason}")
    return clean and s.get('health_status') != 'degraded'


def run(ctx):
    require(len(ctx.cards) == 2, 'B1 requires two reserved physical devices')
    start = datetime.now().astimezone()
    window = dict(start=start.isoformat(), end=(start + timedelta(hours=2)).isoformat(),
                  reference=f'{socket.gethostname()}/B1/{ctx.work.parent.name}/exclusive-including-capacity-oom',
                  cards=ctx.cards, uuids=ctx.uuids)
    write(ctx.work / 'reservation.json', window)
    prepare(ctx)
    require(output('docker', 'network', 'inspect', '-f', '{{.Internal}}', BRIDGE) == 'true',
            'P800 internal bridge required')
    checks, records = {}, {}
    artifacts = EVIDENCE + ['reservation.json']
    limits = ['B1 每个适用用例执行一轮，作为单轮功能验收；性能定级要求独立重复五轮。',
              'P800 Base 未提供通用 CPU 回退计数。']
    names = ('identity', 'smoke', *SKIPPED, *SINGLE, *COMM)
    for name in names:
        args = arguments(ctx, name, window)
        plan = base(ctx, name, args, plan=True)
        expected = 'skipped' if name in SKIPPED else 'applicable'
        require(name == 'identity' or plan['applicability']['status'] == expected, f'Unexpected applicability: {name}')
        require(plan['permissions']['network'] == BRIDGE and not plan['permissions']['privileged_root'],
                'Unexpected container permissions')
        try:
            rc = base(ctx, name, args)
        except TransferError as exc:
            checks[name + '.transfer'] = False
            limits.append(str(exc))
            break
        safe = judge(ctx, name, rc, checks, records, artifacts, limits)
        write(ctx.work / 'benchmark-results.json', records)
        if not safe or (name in ('identity', 'smoke') and not all(checks.values())):
            limits.append(f'{name} 的设备、回收或预检判据未满足，后续用例停止。')
            break
    checks['coverage'] = set(records) == set(names)
    measured = sum(checks.get(n + '.measurement', False) for n in SINGLE + COMM)
    skipped = sum(checks.get(n + '.skipped', False) for n in SKIPPED)
    artifacts.extend(files(ctx.work, ctx.work / 'benchmark-results.json'))
    return dict(checks=checks, metrics=dict(measured=measured, skipped=skipped, cases=records),
                artifacts=inventory(ctx.work, result_artifacts(ctx.work, artifacts), limits), limitations=limits)
