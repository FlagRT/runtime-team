"""Stage locked ascend-train-comm/v4/env/v0 and run O1 Operation suite (+ optional full 52-op matrix)."""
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
    shim = work / 'shim'
    runs_dir = work / 'runs'
    for d in (flagperf, shim, runs_dir):
        d.mkdir()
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
            repo = (os.environ.get('OP_FLAGCX') or os.environ.get('BASE_FLAGCX')
                    or os.environ.get('COMM_FLAGCX') or ROOT / name)
        else:
            repo = ROOT / name
        target = team / name
        run('git', 'clone', '-qn', '--no-hardlinks', str(repo), str(target))
        origin = run('git', '-C', str(repo), 'remote', 'get-url', 'origin').strip()
        run('git', '-C', str(target), 'remote', 'set-url', 'origin', origin)
        run('git', '-C', str(target), 'checkout', '-q', '--detach', sha)
        if run('git', '-C', str(target), 'status', '--porcelain'):
            raise ValueError('unclean mount: ' + name)

    archive = work / 'flagperf-op.tar'
    run('git', '-C', str(ROOT / 'FlagPerf'), 'archive', '-o', str(archive),
        VERSIONS['flagperf'], 'operation', 'base', 'LICENSE.md')
    run('tar', '-xf', str(archive), '-C', str(flagperf))
    shutil.copyfile(CASE / 'scripts/sitecustomize.py', shim / 'sitecustomize.py')
    shutil.copyfile(CASE / 'scripts/check_env.py', work / 'check_env.py')

    # Verify static catalog list & dry-run on host (zero device)
    env_shim = dict(os.environ, FLAGPERF_RESOLVE_OP_RUNTIME='1',
                    FLAGPERF_OP_ROOT=str(flagperf / 'operation'), PYTHONPATH=str(shim))
    cat_out = run(sys.executable, str(flagperf / 'operation/run.py'), 'list', cwd=flagperf, env=env_shim, timeout=60)
    save(work / 'catalog-list.json', json.loads(cat_out))
    dry_out = run(sys.executable, str(flagperf / 'operation/run.py'), 'run',
                  '--vendor', 'ascend', '--execution', 'local', '--device-ids', '0',
                  '--case', 'abs', '--dtype', 'FP32', '--oplib', 'both', '--workload', 'smoke', '--dry-run',
                  cwd=flagperf, env=env_shim, timeout=60)
    save(work / 'dry-run.json', json.loads(dry_out))

    image = SPEC['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')

    return dict(os.environ, WORKSPACE_ROOT=str(team), FLAGRT_WORKSPACE_ROOT=str(team),
                COMPOSE_PROJECT_NAME='fo-' + work.name.lower())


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


def exec_op(container: str, op_args: list[str], *, log_path: Path, expected_rcs=(0,), timeout_s: int = 1800) -> subprocess.CompletedProcess:
    inner = (
        'source /usr/local/Ascend/ascend-toolkit/set_env.sh && '
        'mkdir -p /tmp/op-work /tmp/flagrt-cache/triton && cd /tmp/op-work && '
        + shlex.join(['python3', '/workspace/FlagPerf/operation/run.py', *op_args])
    )
    cmd = [
        'docker', 'exec',
        '-e', 'TORCH_DEVICE_BACKEND_AUTOLOAD=0',
        '-e', 'ASCEND_RT_VISIBLE_DEVICES=0',
        '-e', 'TRITON_CACHE_DIR=/tmp/flagrt-cache/triton',
        '-e', 'FLAGPERF_RESOLVE_OP_RUNTIME=1',
        '-e', 'FLAGPERF_OP_ROOT=/workspace/FlagPerf/operation',
        '-e', 'PYTHONPATH=/opt/flagperf-shim:/workspace/FlagPerf/operation',
        '-e', 'PYTHONDONTWRITEBYTECODE=1',
        container, 'bash', '-c', inner,
    ]
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          check=False, timeout=timeout_s)
    log_path.write_text(proc.stdout or '', encoding='utf-8', errors='replace')
    if proc.returncode not in expected_rcs:
        raise RuntimeError(f'operation/run.py failed (rc={proc.returncode}, expected {expected_rcs}); see {log_path}')
    return proc


def execute(work: Path, env: dict[str, str], before: dict, result: dict, *, full_matrix: bool = False) -> None:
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
        f"      - {work / 'FlagPerf'}:/workspace/FlagPerf:ro\n"
        f"      - {work / 'shim'}:/opt/flagperf-shim:ro\n"
        f"      - {work / 'runs'}:/workspace/runs:rw\n",
        encoding='utf-8',
    )
    compose = ['docker', 'compose', '-p', project, '-f', str(folder / 'docker-compose.yml'), '-f', str(override)]
    result['before'] = before
    result['stage'] = 'T02'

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

        # T03: environment & PEP-420 shim check
        result['stage'] = 'T03'
        run('docker', 'cp', str(work / 'check_env.py'), container + ':/tmp/check_env.py')
        out = run('docker', 'exec',
                  '-e', 'TORCH_DEVICE_BACKEND_AUTOLOAD=0', '-e', 'ASCEND_RT_VISIBLE_DEVICES=0',
                  '-e', 'FLAGPERF_RESOLVE_OP_RUNTIME=1', '-e', 'FLAGPERF_OP_ROOT=/workspace/FlagPerf/operation',
                  '-e', 'PYTHONPATH=/opt/flagperf-shim:/workspace/FlagPerf/operation',
                  container, 'bash', '-c',
                  'source /usr/local/Ascend/ascend-toolkit/set_env.sh && python3 /tmp/check_env.py /workspace/runs/device.json',
                  timeout=180)
        (work / 'check-env.log').write_text(out, encoding='utf-8')
        shutil.copyfile(work / 'runs/device.json', work / 'device.json')
        result['tests']['T03'] = 'pass'

        # T04: 8 representative operators × both (16 tasks across FP32/BF16/FP16/INT32/INT64)
        result['stage'] = 'T04'
        rep_specs = [
            ('rep-fp32', ['--case', 'abs', '--case', 'argmax', '--case', 'cross_entropy_loss', '--dtype', 'FP32']),
            ('rep-bf16', ['--case', 'add', '--case', 'layer_norm', '--dtype', 'BF16']),
            ('rep-fp16', ['--case', 'bmm', '--dtype', 'FP16']),
            ('rep-int32', ['--case', 'bitwise_and', '--dtype', 'INT32']),
            ('rep-int64', ['--case', 'all', '--dtype', 'INT64']),
        ]
        rep_run_container_paths = []
        for name, extra in rep_specs:
            print(f'[O1] Running representative group {name}...', flush=True)
            exec_op(container, [
                'run', '--vendor', 'ascend', '--execution', 'local', '--device-ids', '0',
                *extra, '--oplib', 'both', '--workload', 'smoke', '--profiling', 'off',
                '--result-root', f'/workspace/runs/{name}',
            ], log_path=work / f'{name}.log', expected_rcs=(0,), timeout_s=900)
            sub = sorted((work / 'runs' / name).glob('operation-*'))[0]
            rep_run_container_paths.append(f'/workspace/runs/{name}/{sub.name}')
        result['tests']['T04'] = 'pass'

        # T05: independent device profiling (--profiling timeline) via msprof + MSTX
        result['stage'] = 'T05'
        for name, extra in (
            ('prof-abs', ['--case', 'abs', '--dtype', 'FP32']),
            ('prof-bmm', ['--case', 'bmm', '--dtype', 'FP16']),
        ):
            print(f'[O1] Running timeline profiling {name}...', flush=True)
            exec_op(container, [
                'run', '--vendor', 'ascend', '--execution', 'local', '--device-ids', '0',
                *extra, '--oplib', 'both', '--workload', 'smoke', '--profiling', 'timeline',
                '--result-root', f'/workspace/runs/{name}',
            ], log_path=work / f'{name}.log', expected_rcs=(0,), timeout_s=900)
        result['tests']['T05'] = 'pass'

        # T06: sealed report rebuild + local merge guard negative + offline diagnose + sealed reference-check
        result['stage'] = 'T06'
        exec_op(container, ['report', '--run-dir', rep_run_container_paths[0]],
                log_path=work / 'report-rebuild.log', expected_rcs=(0,), timeout_s=180)
        exec_op(container, [
            'report', '--run-dir', rep_run_container_paths[0], '--run-dir', rep_run_container_paths[1],
            '--output-dir', '/workspace/runs/merged-neg',
        ], log_path=work / 'report-merge-neg.log', expected_rcs=(1,), timeout_s=180)

        fp32_sub = sorted((work / 'runs/rep-fp32').glob('operation-*'))[0]
        fp32_sum = json.loads((fp32_sub / 'summary.json').read_text(encoding='utf-8'))
        abs_fg = next(t for t in fp32_sum['tasks'] if t['case'] == 'abs' and t['oplib'] == 'flaggems')
        task_cpath = f'/workspace/runs/rep-fp32/{fp32_sub.name}/{abs_fg["directory"]}'
        print('[O1] Running offline diagnose on abs/FP32/flaggems...', flush=True)
        exec_op(container, ['diagnose', '--source-task', task_cpath, '--result-root', '/workspace/runs/diag-offline'],
                log_path=work / 'diag-offline.log', expected_rcs=(0, 2), timeout_s=180)
        # Verify sealed-input deterministic reference-check via official worker.py on copied sealed task
        ref_check_cmd = (
            'source /usr/local/Ascend/ascend-toolkit/set_env.sh && '
            'mkdir -p /workspace/runs/ref-replay && '
            f'cp {shlex.quote(task_cpath)}/task.json {shlex.quote(task_cpath)}/inputs.pt {shlex.quote(task_cpath)}/reference.pt /workspace/runs/ref-replay/ && '
            'python3 /workspace/FlagPerf/operation/runtime/worker.py --root /workspace/runs/ref-replay --phase reference-check'
        )
        proc_rc = subprocess.run(
            ['docker', 'exec', '-e', 'TORCH_DEVICE_BACKEND_AUTOLOAD=0', '-e', 'FLAGPERF_RESOLVE_OP_RUNTIME=1',
             '-e', 'FLAGPERF_OP_ROOT=/workspace/FlagPerf/operation', '-e', 'PYTHONPATH=/opt/flagperf-shim:/workspace/FlagPerf/operation',
             container, 'bash', '-c', ref_check_cmd],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False, timeout=180,
        )
        (work / 'ref-replay.log').write_text(proc_rc.stdout or '', encoding='utf-8', errors='replace')
        if proc_rc.returncode != 0:
            raise RuntimeError(f'sealed reference-check failed (rc={proc_rc.returncode})')
        result['tests']['T06'] = 'pass'

        # T07: negative / known-blocked failure diagnostics check (isnan FP32 nativetorch -> unregistered Torch-FL backend)
        result['stage'] = 'T07'
        print('[O1] Running known-blocked diagnostic verification (isnan FP32 nativetorch)...', flush=True)
        exec_op(container, [
            'run', '--vendor', 'ascend', '--execution', 'local', '--device-ids', '0',
            '--case', 'isnan', '--dtype', 'FP32', '--oplib', 'nativetorch', '--workload', 'smoke',
            '--result-root', '/workspace/runs/neg-blocked',
        ], log_path=work / 'neg-blocked.log', expected_rcs=(1, 2), timeout_s=600)
        blk_sub = sorted((work / 'runs/neg-blocked').glob('operation-*'))[0]
        blk_sum = json.loads((blk_sub / 'summary.json').read_text(encoding='utf-8'))
        blk_task_cpath = f'/workspace/runs/neg-blocked/{blk_sub.name}/{blk_sum["tasks"][0]["directory"]}'
        exec_op(container, ['diagnose', '--source-task', blk_task_cpath, '--result-root', '/workspace/runs/neg-blocked-diagnose'],
                log_path=work / 'neg-blocked-diagnose.log', expected_rcs=(0, 1, 2), timeout_s=180)
        result['tests']['T07'] = 'pass'

        # Optional: full 52-operator × applicable dtypes × both × smoke (308 applicable combinations)
        if full_matrix:
            print('[O1] Running FULL 52-operator × both × smoke matrix (308 applicable combinations)...', flush=True)
            exec_op(container, [
                'run', '--vendor', 'ascend', '--execution', 'local', '--device-ids', '0',
                '--dtype', 'FP32', 'FP16', 'BF16', 'INT32', 'INT16', 'BOOL', 'INT64',
                '--oplib', 'both', '--workload', 'smoke', '--profiling', 'off',
                '--result-root', '/workspace/runs/full-matrix',
            ], log_path=work / 'full-matrix.log', expected_rcs=(0, 1, 2), timeout_s=7200)

        subprocess.run(['docker', 'exec', container, 'chown', '-R', f'{os.getuid()}:{os.getgid()}', '/workspace/runs'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        run(sys.executable, str(CASE / 'scripts/verify.py'), str(work), timeout=120)
        result['metrics'] = json.loads((work / 'metrics.json').read_text(encoding='utf-8'))
        result['metrics']['dies'] = dies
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
    parser.add_argument('--full-matrix', action='store_true',
                        help='Also execute full 52-operator × applicable dtypes × both × smoke (308 combinations)')
    args = parser.parse_args()
    lock = open('/tmp/flagperf-910c-%d.lock' % os.getuid(), 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    tests = {'T%02d' % i: 'skip' for i in range(1, 9)}
    result = dict(
        schema='flagrt.case-summary/v1',
        case=CASE.name,
        mode='train-operation-full-matrix' if args.full_matrix else 'train-operation-representative',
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
    work = Path(tempfile.mkdtemp(prefix=time.strftime('operation-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
    print('operation', work, flush=True)
    result.update(log_directory=work.name, stage='T01')
    try:
        env = prepare(work)
        tests['T01'] = 'pass'
        result['stage'] = 'T02'
        before = select_two_dies(work, rejected, budget)
        execute(work, env, before, result, full_matrix=args.full_matrix)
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
        fm_path = work / 'full_matrix_summary.json'
        if fm_path.is_file():
            shutil.copyfile(fm_path, EVIDENCE / 'full_matrix_summary.json')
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
