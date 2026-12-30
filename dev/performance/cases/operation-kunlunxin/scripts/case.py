"""O1: sealed local runs, independent timeline, replay and catalog coverage."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '_kunlunxin'))
from bench import EVIDENCE, V3, digest, files, output, positive, prepare, read, require, uuid, write
from bench_reports import attachments, inventory

TEAM = '/opt/flagrt/env-v0'
OUT = '/case/out'
CLI = OUT + '/FlagPerf/operation/run.py'
DTYPES = ('FP32', 'FP16', 'BF16', 'INT32', 'INT16', 'BOOL', 'INT64')
LIBS = ('nativetorch', 'flaggems')
REPS = {
    'rep-fp32': ('FP32', ['abs', 'argmax', 'cross_entropy_loss']),
    'rep-bf16': ('BF16', ['add', 'layer_norm']),
    'rep-fp16': ('FP16', ['bmm']),
    'rep-int32': ('INT32', ['bitwise_and']),
    'rep-int64': ('INT64', ['all']),
    'prof-abs': ('FP32', ['abs']),
    'prof-bmm': ('FP16', ['bmm']),
}
# The official -S bootstrap validates the metadata first, then enables site hooks
# only on device workers. CPU references retain FlagPerf's native isolation.
SHELL = f'''set -e
test -z "${{XPU_EVENT_KL3_ENABLE+x}}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 USE_FLAGGEMS=0 TORCH_DEVICE_BACKEND_AUTOLOAD=0
export GIT_CONFIG_GLOBAL=/tmp/o1.gitconfig GIT_OPTIONAL_LOCKS=0
source {TEAM}/enable-gemm-compat.sh >&2
exec "$@"
'''


def setup(ctx):
    prepare(ctx, operation=True)
    # The team's Git 2.34.1 reads safe.directory from a protected config file.
    # Scope that trusted path to this disposable container and this clone only.
    ctx.exec(['git', 'config', '--file', '/tmp/o1.gitconfig', 'safe.directory', OUT + '/FlagPerf'],
             'git-config.log')
    head = ctx.exec(['env', 'GIT_CONFIG_GLOBAL=/tmp/o1.gitconfig', 'git', '-C', OUT + '/FlagPerf',
                     'rev-parse', 'HEAD'], 'git-head.log').stdout.strip()
    require(head == read(ctx.work / 'environment.json')['head'], 'Container Git identity mismatch')
    ctx.exec(['mkdir', '-p', TEAM], 'team-setup.log')
    source = ctx.root / V3 / 'env/v0'
    output('docker', 'cp', str(source) + '/.', f'{ctx.container}:{TEAM}')
    # Keep the original team verification in its own process, without the
    # Operation CLI's own package named runtime on the module search path.
    for name, option in (('baked', ['--baked-only']), ('compat', [])):
        ctx.exec(['env', 'PY=' + ctx.python, 'PYTHONDONTWRITEBYTECODE=1', 'bash', TEAM + '/verify-env.sh',
                  *option, OUT + '/origins'], f'check-{name}.log')
    for name in ('imports-baked-only.json', 'imports.json'):
        origins = read(ctx.work / 'origins' / name)
        require(origins and all(stage.get('passed') is True for stage in origins.values()), name)
    log = (ctx.work / 'check-compat.log').read_text()
    require('[gemm_compat] enabled:' in log and 'flag_gems -> /workspace/FlagGems/src/' in log,
            'Failed to prove GEMM compat activation')
    # In local mode Operation uses a logical index inside the Compose service.
    # Fail before workload execution if it would select a different device.
    probe = """import json, gemm_compat, torch, torch_xmlir
from pathlib import Path
if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
    raise RuntimeError('O1 expects exactly one visible XPU')
Path('/case/out/device.json').write_text(json.dumps(
    dict(logical_id=0, uuid=str(torch.cuda.get_device_properties(0).uuid))))
"""
    ctx.exec(['bash', '-ec', SHELL, 'operation', ctx.python, '-B', '-c', probe], 'device.log')
    require(uuid(read(ctx.work / 'device.json')['uuid']) == uuid(ctx.uuids[0]),
            'O1 framework UUID differs from selected host card')


def cli(ctx, label, args, timeout=300):
    print('[P800 O1]', label, flush=True)
    path = ctx.work / f'{label}-command.json'
    record = dict(argv=[ctx.python, '-B', '-S', CLI, *args], timeout=timeout)
    write(path, record)
    proc = ctx.exec(['bash', '-ec', SHELL, 'operation', *record['argv']],
                    f'{label}.log', timeout=timeout, check=False)
    write(path, dict(record, returncode=proc.returncode))
    return proc


def arguments(label, dtypes, cases):
    args = ['run', '--vendor', 'kunlunxin', '--runtime-profile', 'p800-xpytorch29-v3', '--execution', 'local',
            '--device-ids', '0', '--oplib', 'both', '--workload', 'smoke', '--diagnostics', 'failures',
            '--profiling', 'timeline' if label.startswith('prof-') else 'off',
            '--result-root', f'{OUT}/runs/{label}', '--dtype', *dtypes]
    for case in cases:
        args += ['--case', case]
    return args


def key(task):
    return task['case'], task['dtype'], task['oplib'], task['applicable']


def validate_plan(plan, catalog, dtypes, cases):
    expected = {(case, dtype, lib, dtype in catalog[case])
                for case in cases or catalog for dtype in dtypes for lib in LIBS}
    return (plan.get('execution') == 'local' and plan['runtime_profile'] == 'p800-xpytorch29-v3'
            and plan['device_ids'] == [0] and len(plan['tasks']) == len(expected)
            and {key(t) for t in plan['tasks']} == expected)


def collect(ctx, label, artifacts, limits):
    manifests = list((ctx.work / 'runs' / label).glob('*/artifacts.json'))
    require(len(manifests) == 1, f'{label}: no unique sealed run, see {label}.log')
    root = manifests[0].parent
    manifest = read(root / 'artifacts.json')
    summary = root / 'summary.json'
    require(manifest['schema_version'] == 2 and manifest['files'].get('summary.json') == digest(summary),
            f'{label}: unsealed summary')
    required = [summary, root / 'artifacts.json', root / 'report.md']
    found = files(ctx.work, *required)
    artifacts.extend(found)
    linked, issues = attachments(ctx.work, root, [root / 'report.md'], sealed=manifest['files'])
    artifacts.extend(linked)
    if issues:
        limits.append(f"{label} 报告附件核验异常。{'，'.join(issues[:5])}")
    artifacts.extend(files(ctx.work, ctx.work / f'{label}.log', root / 'plan.json'))
    return root, read(summary), len(found) == len(required) and not issues


def summarize_task(task):
    m = task.get('measurement') or {}
    prof = task.get('profiling') or {}
    timeline = ((prof.get('groups') or [{}])[0].get('timeline') or {})
    observed = m.get('vendor_runtime', {}).get('framework_observation', {})
    return dict(case=task['case'], dtype=task['dtype'], oplib=task['oplib'], status=task['status'],
                directory=task.get('directory'), diagnosis=task.get('diagnosis'), failure_stage=task.get('failure_stage'),
                correctness=(task.get('correctness') or {}).get('status'),
                measurement_correctness=(m.get('correctness') or {}).get('status'),
                routing=(task.get('routing') or {}).get('status'), fallback=task.get('measurement_fallback_observed'),
                phase_consistency=(task.get('phase_consistency') or {}).get('status'),
                memory=(task.get('memory') or {}).get('status'), median_us=m.get('median_us'),
                uuid=observed.get('uuid'), profiling=prof.get('status'), kernels=timeline.get('kernel_count'),
                device_union_us=[call.get('device_union_us') for call in timeline.get('calls', [])])


def trusted(row, expected_uuid):
    return (row['status'] == row['correctness'] == row['measurement_correctness'] == row['routing']
            == row['phase_consistency'] == 'passed' and row['fallback'] is False and row['memory'] == 'measured'
            and positive(row['median_us']) and row['uuid'] is not None and uuid(row['uuid']) == uuid(expected_uuid))


def timeline_ok(row):
    return (row['profiling'] == 'measured' and positive(row['kernels']) and len(row['device_union_us']) == 5
            and all(map(positive, row['device_union_us'])))


def compat_workers(root):
    seen = 0
    sealed = read(root / 'artifacts.json')['files']
    for command in (root / 'workers').glob('*/command.json'):
        path = command.parent / 'bootstrap.json'
        server = command.parent / 'server.log'
        if (command.parent / 'bootstrap-error.json').exists() or any(
                not p.is_file() or sealed.get(str(p.relative_to(root))) != digest(p)
                for p in (command, path, server)):
            return False
        record = read(path)
        if record['cpu_isolated']:
            if record['site_hooks_executed']:
                return False
            continue
        seen += 1
        log = server.read_text(errors='replace')
        if (not record['site_hooks_executed'] or '[gemm_compat] enabled:' not in log
                or '[gemm-compat/sitecustomize]' in log
                or TEAM + '/compat/legacy_sdnn' not in (record['environment'].get('PYTHONPATH') or '')):
            return False
    return seen > 0


def execute(ctx, label, catalog, checks, results, artifacts, limits):
    full = label == 'full-matrix'
    dtypes, cases = (DTYPES, []) if full else ([REPS[label][0]], REPS[label][1])
    args = arguments(label, dtypes, cases)
    dry = cli(ctx, label + '-plan', args + ['--dry-run'])
    require(dry.returncode == 0, dry.stderr[-600:])
    plan = json.loads(dry.stdout)
    require(validate_plan(plan, catalog, dtypes, cases), f'{label}: plan differs from catalog')
    proc = cli(ctx, label, args, timeout=14400 if full else 2400)
    root, summary, reported = collect(ctx, label, artifacts, limits)
    artifacts.extend(files(ctx.work, root / 'git-head.txt', root / 'git-status.txt', root / 'source-manifest.json'))
    tasks = summary['tasks']
    applicable = [summarize_task(t) for t in tasks if t['applicable']]
    require(not any(summary.get(k) for k in ('cleanup_error', 'lease_release_error', 'postflight_error')),
            f'{label}: worker shutdown incomplete')
    checks[label + '.sealed'] = (reported and summary.get('execution') == 'local'
            and read(root / 'plan.json') == plan and (root / 'git-head.txt').read_text().strip() == read(ctx.work / 'environment.json')['head']
            and proc.returncode == {'passed': 0, 'partial': 2, 'failed': 1}.get(summary['status']))
    checks[label + '.coverage'] = (not summary.get('error') and list(map(key, tasks)) == list(map(key, plan['tasks']))
            and all(t.get('status') in ('passed', 'failed', 'partial', 'blocked') if t['applicable']
                    else t.get('status') == 'not-applicable' for t in tasks))
    checks[label + '.compat'] = compat_workers(root)
    checks[label + '.identity'] = all(
        uuid(t['uuid']) == uuid(ctx.uuids[0]) if t['uuid'] else not positive(t['median_us'])
        for t in applicable)
    require(checks[label + '.identity'], f'{label}: measured task has missing or incorrect device identity')
    verified = sum(trusted(t, ctx.uuids[0]) for t in applicable)
    comparisons = summary.get('comparisons', [])
    comparable = sum(c.get('status') == 'comparable' for c in comparisons)
    result = results[label] = dict(status=summary['status'], returncode=proc.returncode, counts=summary['counts'],
             applicable=len(applicable), verified=verified, comparable=comparable, run=root.name,
             by_library={lib: dict(Counter(t['status'] for t in applicable if t['oplib'] == lib)) for lib in LIBS})
    if full:
        checks[label + '.size'] = len(tasks) == 728 and len(applicable) == 308
        checked = {t['case'] for t in applicable if trusted(t, ctx.uuids[0])}
        checks[label + '.counts'] = summary['counts'] == dict(Counter(t['status'] for t in tasks))
        checks[label + '.verified'] = verified == summary['counts'].get('passed', 0) and verified > 0
        result.update(total_tasks=len(tasks), not_applicable=len(tasks) - len(applicable),
                      non_passed_diagnoses=dict(Counter(t['diagnosis'] or 'unspecified'
                                                       for t in applicable if t['status'] != 'passed')))
        result['operators_with_pass'] = len(checked)
        result['operators_without_pass'] = sorted(set(catalog) - checked)
        result['tasks'] = applicable
        write(ctx.work / 'operation-matrix.json', result)
        artifacts.append('operation-matrix.json')
    else:
        result.update(tasks=applicable, comparisons=comparisons)
        checks[label + '.tasks'] = (summary['status'] == 'passed' and verified == len(cases) * 2
                                     and comparable == len(cases))
        if label.startswith('prof-'):
            checks[label + '.timeline'] = len(applicable) == 2 and all(map(timeline_ok, applicable))
            for t in applicable:
                if t['directory']:
                    artifacts.extend(files(ctx.work, root / t['directory'] / 'profiling/timeline/trace.json'))
    if summary['status'] != 'passed' or verified != len(applicable):
        limits.append(f"{label} 原判 {summary['status']}，{len(applicable)} 个适用任务中 {verified} 个通过正确性、路由、身份和显存核验。")
    write(ctx.work / 'operation-results.json', results)
    return root, applicable


def diagnose(ctx, label, source, checks, results, artifacts, limits, replay=False):
    args = ['diagnose', '--source-task', source, '--result-root', f'{OUT}/runs/{label}']
    if replay:
        args += ['--replay', '--execution', 'local']
    proc = cli(ctx, label, args, timeout=1800)
    if not list((ctx.work / 'runs' / label).glob('*/artifacts.json')):
        checks[label] = False
        results[label] = dict(status='no-sealed-run', source=source, returncode=proc.returncode,
                              error=proc.stderr[-600:])
        limits.append(f'{label} 未形成封存结果，见 {label}.log。')
        artifacts.append(f'{label}.log')
        write(ctx.work / 'operation-results.json', results)
        return
    root, summary, reported = collect(ctx, label, artifacts, limits)
    require(not summary.get('cleanup_error'), f'{label}: worker shutdown incomplete')
    checks[label] = (proc.returncode in (0, 2) and reported and summary.get('execution_status') == 'completed'
                     and summary.get('mode') == ('replay' if replay else 'offline') and bool(summary.get('checks')))
    result = results[label] = dict(status=summary['status'], execution_status=summary.get('execution_status'),
                                    checks=len(summary.get('checks', [])), source=source, error=summary.get('error'))
    if replay:
        paths = [root / 'replay' / (p + '.json') for p in ('reference-validation', 'correctness', 'routing')]
        artifacts.extend(files(ctx.work, *paths))
        ref, correct, route = [read(p) if p.is_file() else {} for p in paths]
        result.update(reference=ref.get('status'), correctness=correct.get('status'), routing=route.get('status'))
        checks['reference'] = ref.get('status') == 'passed' and ref.get('reference_reproduced') is True
        checks['device-replay'] = (summary.get('replay_execution') == 'local' and correct.get('status') == 'passed'
                                   and route.get('status') == 'passed')
    if summary['status'] != 'passed':
        limits.append(f"{label} 诊断执行 {result['execution_status']}，覆盖 {summary['status']}。")
    write(ctx.work / 'operation-results.json', results)


def run(ctx):
    require(len(ctx.cards) == 1, 'O1 requires exactly one visible device')
    setup(ctx)
    artifacts = EVIDENCE + ['origins/imports-baked-only.json', 'origins/imports.json', 'check-compat.log',
                            'device.json', 'device.log', 'catalog.log', 'operation-results.json']
    checks, results = {}, {}
    limits = ['O1 使用团队 GEMM 兼容环境，沿用 K-5 数值限制。smoke 数据仅用于功能验收。']
    listing = cli(ctx, 'catalog', ['list', '--vendor', 'kunlunxin'])
    require(listing.returncode == 0, listing.stderr[-600:])
    catalog = {item['case']: item['dtypes'] for item in json.loads(listing.stdout)}
    require(len(catalog) == 52, 'P800 operator catalog changed')
    results['catalog_count'] = len(catalog)
    runs = {}
    for label in REPS:
        root, rows = execute(ctx, label, catalog, checks, results, artifacts, limits)
        runs[label] = f'{OUT}/runs/{label}/{root.name}'
        if label == 'rep-fp32':
            # Continue on individual product failures, never on a broken common bootstrap.
            require(checks[label + '.sealed'] and checks[label + '.compat']
                    and any(positive(r['median_us']) for r in rows), 'FP32 smoke path unavailable')
    fp32 = runs['rep-fp32']
    checks['rebuild'] = cli(ctx, 'report-rebuild', ['report', '--run-dir', fp32]).returncode == 0
    _, _, rebuilt = collect(ctx, 'rep-fp32', artifacts, limits)
    checks['rebuild'] &= rebuilt
    merge = cli(ctx, 'report-merge', ['report', '--run-dir', fp32, '--run-dir', runs['rep-bf16'],
                                      '--output-dir', OUT + '/aggregate'])
    checks['merge-guard'] = merge.returncode == 1 and 'aggregation requires recorded Docker image identity' in merge.stderr
    artifacts += ['report-rebuild.log', 'report-merge.log']
    fg = next(t for t in results['rep-fp32']['tasks'] if t['case'] == 'abs' and t['oplib'] == 'flaggems')
    require(fg['directory'], 'Missing FP32 abs task, see rep-fp32.log')
    source = fp32 + '/' + fg['directory']
    diagnose(ctx, 'diag-offline', source, checks, results, artifacts, limits)
    guard = cli(ctx, 'replay-guard', ['diagnose', '--source-task', source, '--replay',
                                     '--execution', 'docker', '--dry-run'])
    checks['replay-guard'] = guard.returncode == 1 and 'does not match source task execution' in guard.stderr
    artifacts.append('replay-guard.log')
    diagnose(ctx, 'diag-replay', source, checks, results, artifacts, limits, replay=True)
    if ctx.full_matrix:
        label = 'full-matrix'
        root, rows = execute(ctx, label, catalog, checks, results, artifacts, limits)
        runs[label] = f'{OUT}/runs/{label}/{root.name}'
    negative = next((runs[name] + '/' + t['directory'] for name in reversed(runs)
                     for t in results[name]['tasks'] if t['status'] in ('blocked', 'failed') and t['directory']), None)
    if negative:
        diagnose(ctx, 'diag-negative', negative, checks, results, artifacts, limits)
    else:
        limits.append('未观察到失败或阻塞任务，负例只覆盖跨运行合并与重放身份门禁。')
    for key, passed in checks.items():
        if not passed:
            limits.append(f"{key} 未通过，见 {key.split('.')[0]} 相关日志。")
    return dict(checks=checks, metrics=results, artifacts=inventory(ctx.work, artifacts, limits), limitations=limits)
