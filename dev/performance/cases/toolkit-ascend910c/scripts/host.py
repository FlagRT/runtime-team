"""Run B2 Ascend Vendor Toolkit (13 cases) on host following team host-diagnostics discipline."""
from __future__ import annotations

import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import traceback

CASE = Path(__file__).resolve().parents[1]
ROOT = CASE.parents[3]
VERSIONS = json.loads((CASE.parents[1] / 'delivery/ascend910c-base-toolkit-op-r4/versions.json').read_text(encoding='utf-8'))
TRAIN_SPEC = VERSIONS['environments']['train']
HOST_SPEC = VERSIONS['environments']['host_toolkit']
EVIDENCE = CASE / 'evidence'

ALL_CASES = (
    'computation-BF16',
    'computation-FP16',
    'computation-FP32',
    'computation-INT8',
    'main_memory-bandwidth',
    'main_memory-capacity',
    'interconnect-h2d',
    'interconnect-d2h',
    'interconnect-h2d-latency',
    'interconnect-d2h-latency',
    'interconnect-P2P_intraserver',
    'interconnect-P2P_intraserver-latency',
    'interconnect-MPI_intraserver',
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


def locate_toolbox(validate_fn) -> tuple[Path, str, str]:
    candidates = []
    if os.environ.get('FLAGPERF_TOOLBOX_DIR'):
        candidates.append(Path(os.environ['FLAGPERF_TOOLBOX_DIR']))
    candidates.extend([
        Path.home() / 'Ascend/toolbox',
        Path(HOST_SPEC['toolbox_default_path']),
        Path('/usr/local/Ascend/toolbox'),
    ])
    seen = set()
    errors = []
    for cand in candidates:
        resolved = cand.expanduser().resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        info_file = resolved / 'latest/ascend_toolbox_install.info'
        if not info_file.is_file():
            errors.append(f'{resolved}: missing install info')
            continue
        info_text = info_file.read_text(encoding='utf-8')
        try:
            ver = validate_fn(info_text)
            return resolved, ver, info_text
        except Exception as exc:
            errors.append(f'{resolved}: {exc}')
    raise RuntimeError('No Ascend MindCluster ToolBox >= 26.1.0 found: ' + '; '.join(errors))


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


def cleanup_probes(work: Path) -> None:
    for pid in run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.device-probe={work}').split():
        subprocess.run(['docker', 'rm', '-f', pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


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
            if all(probe_die(work, TRAIN_SPEC['image']['id'], d) for d in pair):
                return {d: before[d] for d in pair}
        if budget[0] is None:
            budget[0] = time.monotonic() + 1800
            print('Waiting for 2 available 910C dies (up to 30 min)', flush=True)
        left = budget[0] - time.monotonic()
        if left <= 0:
            raise TimeoutError('no available 2-die window')
        time.sleep(min(60, left))
        rejected.clear()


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

    tests = {'T%02d' % i: 'skip' for i in range(1, 10)}
    result = dict(
        schema='flagrt.case-summary/v1',
        case=CASE.name,
        mode='host-ascend-toolkit',
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        flagperf=VERSIONS['flagperf'],
        result='FAIL',
        criteria='REPORT.md#criteria',
        image=TRAIN_SPEC['image'],
        env=HOST_SPEC,
        tests=tests,
    )
    work = Path(tempfile.mkdtemp(prefix=time.strftime('toolkit-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
    print('toolkit', work, flush=True)
    result.update(log_directory=work.name, stage='T01')
    budget = [None]
    rejected: set[int] = set()
    before = None

    try:
        # T01: export pinned FlagPerf, verify ToolBox >= 26.1.0, CANN hccl_test, mpich, and static dry-run
        fp = work / 'FlagPerf'
        fp.mkdir()
        archive = work / 'flagperf-base.tar'
        run('git', '-C', str(ROOT / 'FlagPerf'), 'archive', '-o', str(archive),
            VERSIONS['flagperf'], 'base', 'LICENSE.md')
        run('tar', '-xf', str(archive), '-C', str(fp))
        if run('docker', 'image', 'inspect', '-f', '{{.Id}}', TRAIN_SPEC['image']['ref']).strip() != TRAIN_SPEC['image']['id']:
            raise ValueError('probe image id mismatch')

        for p in (str(fp), str(fp / 'base')):
            if p not in sys.path:
                sys.path.insert(0, p)
        from executors.toolkit import generate_report_safely, validate_toolbox_version, write_summary, utc_now
        from base.vendors.ascend.provider import run_host_preflight

        toolbox_dir, toolbox_ver, toolbox_info = locate_toolbox(validate_toolbox_version)
        hccl_bin = Path(HOST_SPEC['hccl_test_bin'])
        if not hccl_bin.is_file():
            raise RuntimeError(f'missing host hccl_test binary: {hccl_bin}')
        mpich_dir = Path(HOST_SPEC['mpich_host_path'])
        if not (mpich_dir / 'bin/mpirun').is_file() or not (mpich_dir / 'lib/libmpi.so.12').exists():
            raise RuntimeError(f'missing host mpich-3.2.1: {mpich_dir}')

        dry_cmd = [
            sys.executable, str(fp / 'base/run.py'), 'toolkit', 'run',
            '--device-ids', '0,1', '--hccl-min-bytes', '8K', '--hccl-max-bytes', '64M', '--dry-run',
        ]
        for c in ALL_CASES:
            dry_cmd += ['--case', c]
        dry_plan = json.loads(run(*dry_cmd, cwd=fp, timeout=60))
        save(work / 'dry-run.json', dry_plan)
        tests['T01'] = 'pass'

        # T02: 910C single-die gating + official host preflight
        result['stage'] = 'T02'
        before = select_two_dies(work, rejected, budget)
        result['before'] = before
        dies = list(before)
        result_dir = work / 'toolkit-run'
        result_dir.mkdir()
        preflight_path = run_host_preflight(result_dir, list(range(16)), device_ids=','.join(map(str, dies)))
        preflight = json.loads(preflight_path.read_text(encoding='utf-8'))
        tests['T02'] = 'pass'

        # T03: run official evidence_runner.py on host (non-root) for all 13 cases
        result['stage'] = 'T03'
        runner = fp / 'base/toolkits/_common/ascend/A3/evidence_runner.py'
        dmi_log_dir = result_dir / 'ascend-dmi-log'
        dmi_log_dir.mkdir()
        wall_started = time.perf_counter()
        started_at = utc_now()
        run_id = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        runner_cmd = [
            sys.executable, str(runner),
            '--output', str(result_dir / 'toolkit-evidence'),
            '--allow-disruptive-dmi',
            '--device-ids', ','.join(map(str, dies)),
            '--selection-source', 'device-ids',
            '--compute-monitor', 'on',
            '--data-movement-monitor', 'on',
            '--hccl-min-bytes', '8K',
            '--hccl-max-bytes', '64M',
            '--cases', *ALL_CASES,
        ]
        shell_cmd = (
            f'source {shlex.quote(str(toolbox_dir / "set_env.sh"))} && '
            f'source {shlex.quote(str(Path(HOST_SPEC["cann_host_path"]) / "set_env.sh"))} && '
            f'export PATH={shlex.quote(str(mpich_dir / "bin"))}:"$PATH" && '
            f'export LD_LIBRARY_PATH={shlex.quote(str(mpich_dir / "lib"))}:/usr/local/Ascend/driver/lib64/driver/:"${{LD_LIBRARY_PATH:-}}" && '
            f'export FLAGPERF_EXECUTION_CONTEXT=host && '
            f'exec {shlex.join(runner_cmd)}'
        )
        print(f'[B2] Running 13 Ascend Toolkit cases on host dies {dies} (ToolBox {toolbox_ver})...', flush=True)
        proc = subprocess.run(['bash', '-c', shell_cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              check=False, timeout=2400)
        (result_dir / 'runner.log').write_text(proc.stdout or '', encoding='utf-8', errors='replace')
        manifest_path = result_dir / 'toolkit-evidence/manifest.json'
        if not manifest_path.is_file():
            raise RuntimeError(f'toolkit manifest missing (rc={proc.returncode})')
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))

        final_summary = {
            'schema_version': 1,
            'run_id': run_id,
            'started_at': started_at,
            'finished_at': utc_now(),
            'wall_clock_duration_s': round(time.perf_counter() - wall_started, 4),
            'status': manifest.get('status', 'failed'),
            'kind': 'toolkit',
            'suite': 'ascend-toolkit',
            'execution_context': 'host',
            'host_config': 'host-direct (team host-diagnostics policy)',
            'image': 'host (non-container; probe image ' + TRAIN_SPEC['image']['ref'] + ')',
            'image_id': TRAIN_SPEC['image']['id'],
            'privileged_root': False,
            'compute_monitor': 'on',
            'data_movement_monitor': 'on',
            'toolbox_host_path': str(toolbox_dir),
            'toolbox_install_info': toolbox_info,
            'toolbox_minimum_version': '26.1.0',
            'toolbox_version': toolbox_ver,
            'device_nodes_exposed': [f'/dev/davinci{i}' for i in range(16)],
            'device_nodes_requested': [f'/dev/davinci{d}' for d in dies],
            'selection': preflight['selection'],
            'host_preflight': {'path': str(preflight_path.relative_to(result_dir)), 'result': preflight},
            'container_returncode': proc.returncode,
            'fallback_count': (proc.stdout or '').count('[flagos cpu_fallback]'),
            'toolkit_evidence': {
                'path': str(manifest_path.relative_to(result_dir)),
                'schema_version': manifest.get('schema_version'),
                'status': manifest.get('status'),
            },
            'resolved_plan': {**dry_plan, 'mode': 'execution', 'selection': preflight['selection'],
                              'execution_context': 'host', 'command': runner_cmd},
        }
        write_summary(result_dir, final_summary)
        save(result_dir / 'resolved-plan.json', final_summary['resolved_plan'])
        tests['T03'] = 'pass'

        # T08: generate official Markdown + SVG toolkit report
        result['stage'] = 'T08'
        generate_report_safely(result_dir)

        # T04-T08 verification via verify.py
        result['stage'] = 'T04'
        run(sys.executable, str(CASE / 'scripts/verify.py'), str(work), timeout=120)
        result['metrics'] = json.loads((work / 'metrics.json').read_text(encoding='utf-8'))
        result['metrics']['dies'] = dies
        for t in ('T04', 'T05', 'T06', 'T07', 'T08'):
            result['tests'][t] = 'pass'
        result['stage'] = 'T09'
        rc = 0
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        stage_name = result.get('stage', 'T01')
        rc = 2 if stage_name in ('T01', 'T02') else 1
        tests[stage_name] = 'error' if rc == 2 else 'fail'
    finally:
        cleanup_probes(work)
        if before is not None:
            for _ in range(20):
                after, _ = devices(work / 'after.log')
                if all(not after[i]['processes'] and after[i]['hbm_mb'] <= d['hbm_mb'] + 128
                       and after[i]['health'] == 'OK' and not after[i]['core'] for i, d in before.items()):
                    result['after'] = {i: after[i] for i in before}
                    tests['T09'] = 'pass'
                    break
                time.sleep(3)
            else:
                tests['T09'] = 'fail'
                rc = 1

    if rc == 0:
        result.pop('stage', None)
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
