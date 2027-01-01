"""Stage a private copy of locked ascend-train-comm/v4/env/v0 and run B1 Base Benchmark suite."""
from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

CASE = Path(__file__).resolve().parents[1]
ROOT = CASE.parents[3]
VERSIONS = json.loads((CASE.parents[1] / 'delivery/ascend910c-base-toolkit-op-r4/versions.json').read_text(encoding='utf-8'))
SPEC = VERSIONS['environments']['train']
EVIDENCE = CASE / 'evidence'

SUPPORTED_SINGLE_DIE = (
    'computation-FP16',
    'computation-BF16',
    'computation-FP32',
    'computation-INT8',
    'main_memory-bandwidth',
    'interconnect-h2d',
    'interconnect-d2h',
    'main_memory-capacity',
)
SUPPORTED_DUAL_DIE = (
    ('interconnect-MPI_intraserver', None),
    ('interconnect-P2P_intraserver', 'benchmarks/interconnect-P2P_intraserver/ascend/case_config.smoke.yaml'),
)
UNSUPPORTED_CASES = (
    'computation-FP64',
    'computation-FP8',
    'computation-TF32',
    'interconnect-MPI_interserver',
    'interconnect-P2P_interserver',
)

DEVICE_PROBE = """\
import errno
import os
import sys

node = sys.argv[1]
try:
    os.close(os.open(node, os.O_RDWR))
except OSError as exc:
    sys.exit(f"open {node}: {errno.errorcode.get(exc.errno, exc.errno)} ({exc.strerror})")
print(f"open {node}: OK (O_RDWR)", flush=True)
import torch_npu
count = torch_npu.npu.device_count()
print(f"device_count={count}")
sys.exit(0 if count == 1 else 1)
"""


def run(*args, **opts):
    return subprocess.run(args, check=True, text=True, stdout=opts.pop('stdout', subprocess.PIPE),
                          timeout=opts.pop('timeout', 180), **opts).stdout


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def prepare(work: Path) -> dict[str, str]:
    team = work / 'runtime-team'
    flagperf = work / 'FlagPerf'
    runs_dir = work / 'runs'
    flagperf.mkdir()
    runs_dir.mkdir()
    os.chmod(work, 0o755)
    os.chmod(runs_dir, 0o777)

    for name, digest in SPEC['sha256'].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        if sha256_file(dest) != digest:
            raise ValueError('team file changed: ' + name)

    for name, sha in SPEC['mounted_repos'].items():
        if name == 'FlagCX':
            repo = (os.environ.get('BASE_FLAGCX') or os.environ.get('COMM_FLAGCX')
                    or os.environ.get('COMP_FLAGCX') or ROOT / name)
        else:
            repo = ROOT / name
        target = team / name
        run('git', 'clone', '-qn', '--no-hardlinks', str(repo), str(target))
        origin = run('git', '-C', str(repo), 'remote', 'get-url', 'origin').strip()
        run('git', '-C', str(target), 'remote', 'set-url', 'origin', origin)
        run('git', '-C', str(target), 'checkout', '-q', '--detach', sha)
        if run('git', '-C', str(target), 'status', '--porcelain'):
            raise ValueError('unclean mount: ' + name)

    archive = work / 'flagperf-base.tar'
    run('git', '-C', str(ROOT / 'FlagPerf'), 'archive', '-o', str(archive),
        VERSIONS['flagperf'], 'base', 'LICENSE.md')
    run('tar', '-xf', str(archive), '-C', str(flagperf))
    shutil.copyfile(CASE / 'scripts/check_env.py', work / 'check_env.py')

    image = SPEC['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')

    return dict(os.environ, WORKSPACE_ROOT=str(team), FLAGRT_WORKSPACE_ROOT=str(team),
                COMPOSE_PROJECT_NAME='fb-' + work.name.lower())


def run_static_dry_runs(work: Path) -> dict[str, dict]:
    fp = work / 'FlagPerf'
    base_dir = fp / 'base'
    results: dict[str, dict] = {}
    all_specs = (
        [(c, 'configs/ascend910_cann9_local.yaml', None, '0', None) for c in SUPPORTED_SINGLE_DIE]
        + [(c, 'configs/ascend910_cann9_p2p.yaml', ov, '0,1', 2) for c, ov in SUPPORTED_DUAL_DIE]
        + [(c, 'configs/ascend910_cann9_local.yaml', None, '0', None) for c in UNSUPPORTED_CASES]
    )
    for case, cfg_rel, ov_rel, dev_spec, nproc in all_specs:
        cmd = [sys.executable, str(base_dir / 'run.py'), 'benchmark', 'run',
               '--config', str(base_dir / cfg_rel), '--case', case, '--device-ids', dev_spec, '--dry-run']
        if ov_rel:
            cmd += ['--case-config', str(base_dir / ov_rel)]
        if nproc is not None:
            cmd += ['--nproc-per-node', str(nproc)]
        if case == 'main_memory-capacity':
            cmd.append('--allow-high-risk-case')
        out = run(*cmd, cwd=fp, timeout=60)
        results[case] = json.loads(out)
    save(work / 'dry-runs.json', results)
    return results


def devices(path: Path):
    output = run('npu-smi', 'info', timeout=20)
    path.write_text(output, encoding='utf-8')
    dies, mapping, pids = {}, {}, {}
    for line in output.splitlines():
        fields = [x.strip() for x in line.split('|')]
        if len(fields) < 4:
            continue
        pair = fields[1].split()
        if len(pair) == 2 and pair[1].startswith('Ascend910'):
            npu, health = pair[0], fields[2]
        elif re.match(r'[0-9a-fA-F]+:[0-9a-fA-F]+:', fields[2]):
            chip, die = pair
            mapping[npu, chip] = int(die)
            hbm = re.search(r'(\d+)\s*/\s*\d+\s*\|\s*$', line)
            dies[int(die)] = dict(npu=int(npu), health=health, core=int(fields[3].split()[0]),
                                  hbm_mb=int(hbm[1]), processes=0)
        elif len(pair) == 2 and fields[2].isdigit():
            die_id = mapping[tuple(pair)]
            dies[die_id]['processes'] += 1
            pids[int(fields[2])] = int(pair[0])
    if not dies or 'Process id' not in output:
        raise ValueError('unknown npu-smi output')
    return dies, pids


def active_container_conflict(selected_dies, active_npu_pids) -> bool:
    ids = run('docker', 'ps', '-q').split()
    if not ids:
        return False
    infos = json.loads(run('docker', 'inspect', *ids))
    want_nodes = {f'/dev/davinci{d}' for d in selected_dies}
    for info in infos:
        host = info['HostConfig']
        mapped = {d['PathOnHost'] for d in (host.get('Devices') or []) if d['PathOnHost'].startswith('/dev/davinci')}
        shares = bool(host.get('Privileged')) or bool(mapped & want_nodes)
        if not shares:
            continue
        rows = run('docker', 'top', info['Id'], '-eo', 'pid').splitlines()[1:]
        host_pids = {int(r.split()[0]) for r in rows if r.strip()}
        if host_pids & set(active_npu_pids):
            return True
    return False


def probe_die(work: Path, image_id: str, die: int) -> bool:
    node = f'/dev/davinci{die}'
    proc = subprocess.run(
        ['docker', 'run', '--rm', '--pull=never', '--runtime=runc', '--network=host',
         '--label', f'io.flagrt.device-probe={work}', '--entrypoint', 'python3',
         '--volume', '/usr/local/Ascend/driver:/usr/local/Ascend/driver:ro',
         '--device', node, '--device', '/dev/davinci_manager', '--device', '/dev/devmm_svm',
         '--device', '/dev/hisi_hdc', image_id, '-c', DEVICE_PROBE, node],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90,
    )
    (work / f'device-probe-die-{die}.log').write_text(proc.stdout, encoding='utf-8')
    return proc.returncode == 0


def select_two_dies(work: Path, rejected: set[int], budget: list):
    while True:
        before, pids = devices(work / 'before.log')
        free = sorted(i for i, d in before.items() if i not in rejected and d['health'] == 'OK'
                      and not d['processes'] and not d['core'] and d['hbm_mb'] < 4096)
        pairs = []
        free_set = set(free)
        for d in free:
            if d % 2 == 0 and (d + 1) in free_set:
                pairs.append((d, d + 1))
        if not pairs and len(free) >= 2:
            pairs.append((free[0], free[1]))
        for pair in pairs:
            if active_container_conflict(pair, pids):
                continue
            if all(probe_die(work, SPEC['image']['id'], d) for d in pair):
                return {d: before[d] for d in pair}
        if budget[0] is None:
            budget[0] = time.monotonic() + 1800
            print('Waiting for 2 available 910C dies (up to 30 min)', flush=True)
        left = budget[0] - time.monotonic()
        if left <= 0:
            raise TimeoutError('no available 2-die window')
        time.sleep(min(60, left))
        rejected.clear()


def cleanup_probes(work: Path) -> None:
    for pid in run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.device-probe={work}').split():
        subprocess.run(['docker', 'rm', '-f', pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_one_base_case(
    work: Path,
    container: str,
    image_info: dict,
    case: str,
    selected_host_dies: list[int],
    *,
    override_rel: str | None = None,
    master_port: int = 29721,
    timeout_s: int = 600,
) -> dict:
    fp_root = work / 'FlagPerf'
    base_dir = fp_root / 'base'
    for p in (str(fp_root), str(base_dir)):
        if p not in sys.path:
            sys.path.insert(0, p)

    from base.vendors.registry import get_provider
    from benchmarks.case_assets import resolve_case_assets, portable_assets
    from benchmark_monitor import (
        create_usage_monitor,
        finalize_benchmark_monitor_safely,
        monitor_policy,
        prepare_benchmark_event_exchange,
        resolve_monitor_targets,
    )
    from executors.benchmark import (
        aggregate_benchmark_status,
        generate_benchmark_report,
        parse_benchmark_results,
    )
    from executors.common import BaseRunContext, utc_now, write_json

    provider = get_provider('ascend')
    case_dir = work / 'runs' / case
    case_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(case_dir, 0o777)
    nproc = len(selected_host_dies)
    override_path = (base_dir / override_rel) if override_rel else None
    assets = resolve_case_assets(base_dir, case, 'ascend', override_path)
    portable = portable_assets(assets)
    write_json(case_dir / 'case-assets.json', portable)

    stored_cfg = {}
    for label, rec in assets['configurations'].items():
        src = Path(rec['path'])
        dst = case_dir / 'case-config' / f'{label}.yaml'
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        stored_cfg[label] = {**rec, 'artifact_path': dst.relative_to(case_dir).as_posix()}

    expected_all = list(range(16))
    host_cfg = {
        'schema_version': 1,
        'vendor': 'ascend',
        'image': SPEC['image']['ref'],
        'expected_device_ids': expected_all,
        'runtime_profile': 'torch_fl_2.10_flagcx' if nproc == 2 else 'torch_fl_2.10',
    }
    ctx = BaseRunContext(device_ids=','.join(map(str, selected_host_dies)))
    wall_started = time.perf_counter()
    run_id = f'r4-{case}-{datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")}'
    preflight_path = provider.preflight(case_dir, host_cfg, ctx, label='host-preflight')
    preflight = json.loads(preflight_path.read_text(encoding='utf-8'))
    bindings = provider.bindings(preflight, selected_host_dies)
    monitor_targets = resolve_monitor_targets(preflight, selected_host_dies, provider=provider)
    event_exchange = prepare_benchmark_event_exchange(case_dir)

    visible_local = ','.join(str(i) for i in range(nproc))
    inner_cmd = [
        'python3', '/tmp/FlagPerf/base/benchmark_worker.py',
        '--case-assets', f'/workspace/runs/{case}/case-assets.json',
        '--case_name', case,
        '--nnodes', '1',
        '--nproc_per_node', str(nproc),
        '--node_rank', '0',
        '--master_addr', '127.0.0.1',
        '--master_port', str(master_port),
        '--host_addr', '127.0.0.1',
        '--vendor', 'ascend',
        '--bench_or_tool', 'BENCHMARK',
        '--perf_path', '/tmp/FlagPerf/base',
        '--log_dir', f'/workspace/runs/{case}',
        '--log_level', 'INFO',
        '--monitor-events',
    ]
    inner_shell = 'source /usr/local/Ascend/ascend-toolkit/set_env.sh && exec ' + shlex.join(inner_cmd)
    docker_cmd = [
        'docker', 'exec',
        '-e', 'TORCH_DEVICE_BACKEND_AUTOLOAD=0',
        '-e', f'ASCEND_RT_VISIBLE_DEVICES={visible_local}',
        '-e', 'GEMS_VENDOR=ascend',
        '-e', 'TRITON_ENABLE_TASKQUEUE=false',
        '-e', 'TRITON_CACHE_DIR=/tmp/flagrt-cache/triton',
        '-e', 'FLAGOS_LOG_FALLBACK=1',
        '-e', 'HCCL_WHITELIST_DISABLE=1',
        '-e', 'DO_NOT_TRACK=1',
        '-e', 'PYTHONDONTWRITEBYTECODE=1',
    ]
    if nproc == 2:
        docker_cmd += ['-e', 'FLAGCX_TORCH_BACKEND=flagos']
    docker_cmd += [container, 'bash', '-c', inner_shell]

    static_plan = {
        'schema_version': 1,
        'kind': 'benchmark',
        'mode': 'execution',
        'host_config': SPEC['dir'],
        'image': SPEC['image']['ref'],
        'case': case,
        'vendor': 'ascend',
        'vendor_display_name': 'Ascend',
        'case_assets': portable,
        'case_config': stored_cfg,
        'nproc_per_node': nproc,
        'monitoring': monitor_policy(True, provider=provider),
        'worker': 'benchmark_worker.py',
    }
    resolved_plan = {
        **static_plan,
        'runtime_identity': {'image_id': image_info['Id']},
        'selection': preflight['selection'],
        'monitor_event_exchange': event_exchange,
        'container_name': container,
        'command': docker_cmd,
    }
    write_json(case_dir / 'resolved-plan.json', resolved_plan)

    summary = {
        'schema_version': 3,
        'vendor': 'ascend',
        'vendor_display_name': 'Ascend',
        'run_id': run_id,
        'kind': 'benchmark',
        'case': case,
        'started_at': utc_now(),
        'status': 'running',
        'execution_status': 'running',
        'measurement_status': 'not_started',
        'monitoring_status': 'running',
        'host_config': SPEC['dir'],
        'static_plan': static_plan,
        'resolved_plan': resolved_plan,
        'case_config': stored_cfg,
        'runtime': {
            'image': SPEC['image']['ref'],
            'image_id': image_info['Id'],
            'image_labels': image_info.get('Config', {}).get('Labels') or {},
            'team_env_dir': SPEC['dir'],
            'torch_fl_opt_in': 'TORCH_DEVICE_BACKEND_AUTOLOAD=0',
        },
        'selection': preflight['selection'],
        'device_bindings': [b.record() for b in bindings],
        'host_preflight': {'path': str(preflight_path.relative_to(case_dir)), 'result': preflight},
        'monitoring': {'status': 'running', 'policy': monitor_policy(True, provider=provider), 'targets': monitor_targets, 'event_exchange': event_exchange},
        'report_generation': {'status': 'not_started'},
    }
    write_json(case_dir / 'summary.json', summary)

    usage_monitor = create_usage_monitor(monitor_targets, provider=provider)
    usage_monitor.start()
    started_at = utc_now()
    started_ns = time.monotonic_ns()
    timed_out = False
    try:
        proc = subprocess.run(docker_cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=timeout_s)
        runner_log = proc.stdout or ''
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        runner_log = (exc.stdout.decode(errors='replace') if isinstance(exc.stdout, bytes) else (exc.stdout or '')) + f'\nTIMEOUT after {timeout_s}s\n'
        returncode = 124
    finally:
        finished_ns = time.monotonic_ns()
        container_record = {
            'schema_version': 1,
            'kind': 'container-window',
            'case': case,
            'container_name': container,
            'started_at': started_at,
            'finished_at': utc_now(),
            'started_monotonic_ns': started_ns,
            'finished_monotonic_ns': finished_ns,
            'duration_s': round((finished_ns - started_ns) / 1e9, 9),
        }
        monitor_result = finalize_benchmark_monitor_safely(
            usage_monitor, case_dir, container_record, selected_host_dies, nproc, monitor_targets,
            None, provider=provider, bindings=bindings,
        )

    subprocess.run(['docker', 'exec', container, 'chown', '-R', f'{os.getuid()}:{os.getgid()}', f'/workspace/runs/{case}'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)

    (case_dir / 'runner.log').write_text(runner_log, encoding='utf-8', errors='replace')
    bench_log_path = case_dir / case / '127.0.0.1_noderank0' / 'benchmark.log.txt'
    bench_log = bench_log_path.read_text(encoding='utf-8', errors='replace') if bench_log_path.is_file() else ''
    parsed = parse_benchmark_results(bench_log, nproc)
    parsed.update({
        'case': case,
        'container_returncode': returncode,
        'timed_out': timed_out,
        'fallback_count': sum(runner_log.count(m) + bench_log.count(m) for m in provider.fallback_markers),
        'benchmark_log': str(bench_log_path.relative_to(case_dir)) if bench_log_path.is_file() else None,
    })
    if parsed['fallback_count']:
        parsed['status'] = 'failed'
        parsed['failure_reason'] = 'cpu-fallback-detected'
    write_json(case_dir / 'benchmark-result.json', parsed)

    exec_status = 'passed' if returncode == 0 else 'failed'
    meas_status = parsed['status']
    mon_status = str(monitor_result['status'])
    status = aggregate_benchmark_status(exec_status, meas_status, mon_status, monitor_enabled=True)

    # Brief settle for OOM / communication teardown before host-postflight.
    if case in ('main_memory-capacity', 'interconnect-MPI_intraserver', 'interconnect-P2P_intraserver'):
        time.sleep(2)
    try:
        post_path = provider.preflight(case_dir, host_cfg, ctx, label='host-postflight')
        summary['host_postflight'] = {
            'status': 'passed',
            'path': str(post_path.relative_to(case_dir)),
            'result': json.loads(post_path.read_text(encoding='utf-8')),
        }
    except Exception as exc:
        summary['host_postflight'] = {'status': 'failed', 'error': str(exc), 'error_type': type(exc).__name__}
        if status == 'passed':
            status = 'partial'

    summary.update({
        'status': status,
        'execution_status': exec_status,
        'measurement_status': meas_status,
        'monitoring': monitor_result,
        'monitoring_status': mon_status,
        'container_returncode': returncode,
        'timed_out': timed_out,
        'benchmark_result': 'benchmark-result.json',
        'finished_at': utc_now(),
        'wall_clock_duration_s': round(time.perf_counter() - wall_started, 4),
    })
    write_json(case_dir / 'summary.json', summary)
    generate_benchmark_report(case_dir)
    final_summary = json.loads((case_dir / 'summary.json').read_text(encoding='utf-8'))
    print(f'[B1] {case}: exec={exec_status} meas={meas_status} mon={mon_status} report={final_summary["report_generation"]["status"]} ({final_summary["wall_clock_duration_s"]}s)', flush=True)
    return final_summary


def execute(work: Path, env: dict[str, str], before: dict, result: dict) -> None:
    team = work / 'runtime-team'
    folder = team / SPEC['dir']
    dies = list(before)
    project = env['COMPOSE_PROJECT_NAME']
    container = f'{project}-910c'
    env.update(TRAIN_DIE_A=str(dies[0]), TRAIN_DIE_B=str(dies[1]))
    override = work / 'compose.case.yml'
    override.write_text(
        f"services:\n"
        f"  runtime-dev:\n"
        f"    container_name: {container}\n"
        f"    labels:\n"
        f"      io.flagrt.case-run: {work}\n"
        f"    volumes:\n"
        f"      - {work / 'runs'}:/workspace/runs:rw\n",
        encoding='utf-8',
    )
    compose = ['docker', 'compose', '-p', project, '-f', str(folder / 'docker-compose.yml'), '-f', str(override)]
    result['before'] = before
    result['stage'] = 'T02'
    image_info = json.loads(run('docker', 'image', 'inspect', SPEC['image']['ref']))[0]

    try:
        with (work / 'up.log').open('w', encoding='utf-8') as log:
            run(sys.executable, str(team / 'dev/lib/baseline.py'), 'check', str(folder),
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            run(*compose, 'up', '-d', '--no-recreate', '--wait', '--wait-timeout', '360',
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=420)
            run(sys.executable, str(team / 'dev/lib/baseline.py'), 'check', str(folder),
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
        if run('docker', 'inspect', '-f', '{{.Image}}', container).strip() != SPEC['image']['id']:
            raise ValueError('running image changed')
        result['tests']['T02'] = 'pass'
        result['strict'] = 'pass'

        # T03: verify baked packages + Torch-FL opt-in
        result['stage'] = 'T03'
        run('docker', 'cp', str(work / 'FlagPerf'), container + ':/tmp/FlagPerf')
        run('docker', 'cp', str(work / 'check_env.py'), container + ':/tmp/check_env.py')
        out = run('docker', 'exec', '-e', 'TORCH_DEVICE_BACKEND_AUTOLOAD=0', '-e', 'ASCEND_RT_VISIBLE_DEVICES=0',
                  '-e', 'GEMS_VENDOR=ascend', container, 'bash', '-c',
                  'source /usr/local/Ascend/ascend-toolkit/set_env.sh && python3 /tmp/check_env.py /workspace/runs/device.json',
                  timeout=180)
        (work / 'check-env.log').write_text(out, encoding='utf-8')
        shutil.copyfile(work / 'runs/device.json', work / 'device.json')
        result['tests']['T03'] = 'pass'

        port = 29721
        # T04: 4 core compute cases
        result['stage'] = 'T04'
        for case in ('computation-FP16', 'computation-BF16', 'computation-FP32', 'computation-INT8'):
            run_one_base_case(work, container, image_info, case, [dies[0]], master_port=port, timeout_s=600)
            port += 1

        # T05: 3 memory & transfer cases
        result['stage'] = 'T05'
        for case in ('main_memory-bandwidth', 'interconnect-h2d', 'interconnect-d2h'):
            run_one_base_case(work, container, image_info, case, [dies[0]], master_port=port, timeout_s=600)
            port += 1

        # T06: high-risk isolated HBM capacity case
        result['stage'] = 'T06'
        run_one_base_case(work, container, image_info, 'main_memory-capacity', [dies[0]], master_port=port, timeout_s=600)
        port += 1

        # T07: 2 dual-rank communication cases (MPI AllReduce + P2P smoke)
        result['stage'] = 'T07'
        for case, ov_rel in SUPPORTED_DUAL_DIE:
            run_one_base_case(work, container, image_info, case, [dies[0], dies[1]],
                              override_rel=ov_rel, master_port=port, timeout_s=600)
            port += 1

        # Verify all executed artifacts and compile metrics
        run(sys.executable, str(CASE / 'scripts/verify.py'), str(work), timeout=120)
        result['metrics'] = json.loads((work / 'metrics.json').read_text(encoding='utf-8'))
        result['metrics']['dies'] = dies
        for t in ('T04', 'T05', 'T06', 'T07'):
            result['tests'][t] = 'pass'
        result['stage'] = 'T08'
    finally:
        with (work / 'down.log').open('w', encoding='utf-8') as log:
            subprocess.run(['docker', 'exec', container, 'chown', '-R', f'{os.getuid()}:{os.getgid()}',
                            '/workspace/FlagCX', '/workspace/runs'],
                           stdout=log, stderr=subprocess.STDOUT, check=False)
            subprocess.run(['docker', 'rm', '-f', container], stdout=log, stderr=subprocess.STDOUT, check=False)
            cleanup_probes(work)
        left = run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.case-run={work}').split()
        if left:
            raise RuntimeError('container not removed')
        result['container_removed'] = True
        for _ in range(25):
            after, _ = devices(work / 'after.log')
            if all(not after[i]['processes'] and after[i]['hbm_mb'] <= d['hbm_mb'] + 128
                   and after[i]['health'] == 'OK' and not after[i]['core'] for i, d in before.items()):
                result['after'] = {i: after[i] for i in before}
                result['tests']['T08'] = 'pass'
                break
            time.sleep(3)
        else:
            raise RuntimeError('device did not return to idle')


def count(result: dict) -> None:
    items = list(result['tests'].values())
    result['counts'] = dict(total=len(items), passed=items.count('pass'), failed=items.count('fail'),
                            errors=items.count('error'), skipped=items.count('skip'))
    if items and set(items) == {'pass'}:
        result['result'] = 'PASS'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--update-evidence', action='store_true',
                        default=os.environ.get('FLAGPERF_UPDATE_EVIDENCE') == '1',
                        help='Write verification summary back into tracked evidence/ directory')
    args = parser.parse_args()
    lock = open('/tmp/flagperf-910c-%d.lock' % os.getuid(), 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    tests = {'T%02d' % i: 'skip' for i in range(1, 9)}
    result = dict(
        schema='flagrt.case-summary/v1',
        case=CASE.name,
        mode='train-base-benchmark',
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        flagperf=VERSIONS['flagperf'],
        result='FAIL',
        criteria='REPORT.md#criteria',
        image=SPEC['image'],
        env=dict(dir=SPEC['dir'], mounted_repos=SPEC['mounted_repos'], baked_packages=SPEC['baked_packages']),
        tests=tests,
    )
    budget = [None]
    rejected: set[int] = set()
    work = Path(tempfile.mkdtemp(prefix=time.strftime('base-benchmark-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
    print('base-benchmark', work, flush=True)
    result.update(log_directory=work.name, stage='T01')
    try:
        env = prepare(work)
        run_static_dry_runs(work)
        tests['T01'] = 'pass'
        result['stage'] = 'T02'
        before = select_two_dies(work, rejected, budget)
        execute(work, env, before, result)
        result.pop('stage')
        rc = 0
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        stage_name = result.get('stage', 'T01')
        if stage_name == 'T08' or ('before' in result and tests['T08'] != 'pass'):
            stage_name = 'T08'
        result['stage'] = stage_name
        rc = 2 if stage_name in ('T01', 'T02') else 1
        tests[stage_name] = 'error' if rc == 2 else 'fail'
    result['exit_code'] = rc
    result['state'] = {0: 'completed', 1: 'failed', 2: 'blocked'}[rc]
    count(result)
    save(work / 'summary.json', result)
    print('summary:', work / 'summary.json', flush=True)
    if args.update_evidence:
        save(EVIDENCE / 'summary.json', result)
    return rc


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    try:
        code = main()
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        code = 2
    print('overall:', {0: 'PASS', 1: 'FAIL', 2: 'ERROR'}.get(code, 'ERROR'))
    sys.exit(code)
