"""Stage a private copy of locked ascend-infer-vllm/v2/env/v0 and run F05 host-DCMI telemetry verification."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

CASE = Path(__file__).resolve().parents[1]
ROOT = CASE.parents[3]
VERSIONS = json.loads((CASE.parents[1] / 'delivery/ascend910c-comm-telemetry-replay-r3/versions.json').read_text())
SPEC = VERSIONS['environments']['infer']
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
                          timeout=opts.pop('timeout', 120), **opts).stdout


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def prepare(work):
    team = work / 'runtime-team'
    payload = work / 'telemetry'
    shared = work / 'shared'
    payload.mkdir()
    shared.mkdir()
    os.chmod(work, 0o755)
    os.chmod(shared, 0o755)
    for name, digest in SPEC['sha256'].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        if sha256_file(dest) != digest:
            raise ValueError('team file changed: ' + name)
    archive = work / 'source.tar'
    run('git', '-C', str(ROOT / 'FlagPerf'), 'archive', '-o', str(archive),
        VERSIONS['flagperf'], 'inference', 'LICENSE.md')
    run('tar', '-xf', str(archive), '-C', str(payload))
    save(payload / 'versions.json', VERSIONS)
    for src in (CASE / 'scripts').iterdir():
        if src.is_file():
            shutil.copyfile(src, payload / src.name)
    shutil.copyfile(CASE / 'scripts/task.yaml', shared / 'task.yaml')
    shutil.copyfile(CASE / 'scripts/watch.json', work / 'watch.json')
    models = Path(os.environ.get('FLAGRT_MODELS_DIR', ROOT.parent / 'models')).resolve()
    if not (models / 'Qwen3-Embedding-0.6B/model.safetensors').is_file():
        raise ValueError('missing Qwen3-Embedding-0.6B in ' + str(models))
    image = SPEC['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')
    return dict(os.environ, FLAGRT_MODELS_DIR=str(models), WORKSPACE_ROOT=str(team),
                FLAGRT_WORKSPACE_ROOT=str(team), COMPOSE_PROJECT_NAME='ft-' + work.name.lower())


def devices(path):
    output = run('npu-smi', 'info', timeout=20)
    path.write_text(output)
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


def active_container_conflict(selected_dies, active_npu_pids):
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


def probe_die(work, image_id, die):
    node = f'/dev/davinci{die}'
    proc = subprocess.run(
        ['docker', 'run', '--rm', '--pull=never', '--runtime=runc', '--network=host',
         '--label', f'io.flagrt.device-probe={work}', '--entrypoint', 'python3',
         '--volume', '/usr/local/Ascend/driver:/usr/local/Ascend/driver:ro',
         '--device', node, '--device', '/dev/davinci_manager', '--device', '/dev/devmm_svm',
         '--device', '/dev/hisi_hdc', image_id, '-c', DEVICE_PROBE, node],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90,
    )
    (work / f'device-probe-die-{die}.log').write_text(proc.stdout)
    return proc.returncode == 0


def select_one_die(work, rejected, budget):
    while True:
        before, pids = devices(work / 'before.log')
        free = sorted(i for i, d in before.items() if i not in rejected and d['health'] == 'OK'
                      and not d['processes'] and not d['core'] and d['hbm_mb'] < 4096)
        for d in free:
            if active_container_conflict((d,), pids):
                continue
            if probe_die(work, SPEC['image']['id'], d):
                return {d: before[d]}
        if budget[0] is None:
            budget[0] = time.monotonic() + 1800
            print('Waiting for 1 available 910C die (up to 30 min)', flush=True)
        left = budget[0] - time.monotonic()
        if left <= 0:
            raise TimeoutError('no available 1-die window')
        time.sleep(min(60, left))
        rejected.clear()


def cleanup_probes(work):
    for pid in run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.device-probe={work}').split():
        subprocess.run(['docker', 'rm', '-f', pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def execute(work, env, before, result):
    team = work / 'runtime-team'
    payload = work / 'telemetry'
    shared = work / 'shared'
    folder = team / SPEC['dir']
    die, = list(before)
    project = env['COMPOSE_PROJECT_NAME']
    container = f'{project}-910c'
    env.update(INFER_DIE=str(die))
    host_uid = os.getuid()
    host_gid = os.getgid()
    host_user = pwd.getpwuid(host_uid).pw_name
    fp_py = payload / 'inference'
    fp_env = dict(env, PYTHONPATH=str(fp_py))

    override = work / 'compose.case.yml'
    override.write_text(
        f"services:\n"
        f"  runtime-infer:\n"
        f"    container_name: {container}\n"
        f"    labels:\n"
        f"      io.flagrt.case-run: {work}\n"
        f"    volumes:\n"
        f"      - type: bind\n"
        f"        source: {shared}\n"
        f"        target: /workspace/shared\n"
        f"        read_only: false\n"
    )
    compose = ['docker', 'compose', '-p', project, '-f', str(folder / 'docker-compose.yml'), '-f', str(override)]
    result['before'] = before
    result['stage'] = 'T02'
    watch_proc = None
    watch_log = None
    try:
        with (work / 'up.log').open('w') as log:
            run(sys.executable, str(team / 'dev/lib/baseline.py'), 'check', str(folder),
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            run(*compose, 'up', '-d', '--no-recreate',
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            for _ in range(45):
                st = run('docker', 'inspect', '-f',
                         '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}',
                         container).strip()
                if st == 'running healthy':
                    break
                if not st.startswith('running'):
                    raise RuntimeError(f'container stopped unexpectedly: {st}')
                time.sleep(1)
            else:
                raise TimeoutError('container did not become healthy within 45s')
            run(sys.executable, str(team / 'dev/lib/baseline.py'), 'check', str(folder),
                cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=180)
        if run('docker', 'inspect', '-f', '{{.Image}}', container).strip() != SPEC['image']['id']:
            raise ValueError('running image changed')
        result['tests']['T02'] = 'pass'
        result['strict'] = 'pass'

        result['stage'] = 'T03'
        (work / 'stage').write_text('T03')
        run('docker', 'cp', str(payload), container + ':/tmp/')
        with (work / 'setup.log').open('w') as log:
            setup_cmd = (
                'set -euo pipefail; cd /tmp/telemetry; '
                'python3 -m pip install --no-index --no-deps --no-build-isolation ./inference; '
                'python3 -m pip list --format=json > /workspace/shared/packages.json; '
                f'getent group {host_gid} >/dev/null 2>&1 || echo "{host_user}:x:{host_gid}:" >> /etc/group; '
                f'getent passwd {host_uid} >/dev/null 2>&1 || echo "{host_user}:x:{host_uid}:{host_gid}::/tmp/fp-home:/bin/bash" >> /etc/passwd; '
                'mkdir -p /tmp/fp-home /tmp/flagrt-cache; '
                f'chown -R {host_uid}:{host_gid} /tmp/fp-home /tmp/flagrt-cache; '
                f'ASCEND_RT_VISIBLE_DEVICES=0 python3 check_env.py {die}'
            )
            run('docker', 'exec', container, 'bash', '-c', setup_cmd,
                stdout=log, stderr=subprocess.STDOUT, timeout=300)
        result['tests']['T03'] = 'pass'

        result['stage'] = 'T04'
        (work / 'stage').write_text('T04')
        host_check = run(sys.executable, '-B', '-S', '-m', 'flagprof', 'telemetry', 'check',
                         '--vendor', 'ascend', '--devices', str(die), '--json', env=fp_env, timeout=60)
        (work / 'host-telemetry-check.json').write_text(host_check)
        cont_check = run('docker', 'exec', container, 'python3', '-B', '-m', 'flagprof',
                         'telemetry', 'check', '--vendor', 'ascend', '--devices', 'all', '--json', timeout=60)
        (shared / 'container-telemetry-check.json').write_text(cont_check)

        result['stage'] = 'T05'
        (work / 'stage').write_text('T05')
        watch_log = (work / 'watch.log').open('w')
        watch_proc = subprocess.Popen(
            [sys.executable, '-B', '-S', '-m', 'flagprof', 'watch', 'start',
             '--root', str(shared / 'node'), '--vendor', 'ascend', '--devices', str(die),
             '--config', str(work / 'watch.json')],
            env=fp_env, stdout=watch_log, stderr=subprocess.STDOUT,
        )
        for _ in range(60):
            if watch_proc.poll() is not None:
                raise RuntimeError(f'watch exited early rc={watch_proc.returncode}')
            p = subprocess.run([sys.executable, '-B', '-S', '-m', 'flagprof', 'watch', 'status',
                                '--root', str(shared / 'node')],
                               env=fp_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if p.returncode == 0:
                try:
                    st = json.loads(p.stdout)
                    if st.get('status') == 'running':
                        (work / 'watch-status.json').write_text(p.stdout)
                        break
                except ValueError:
                    pass
            time.sleep(0.5)
        else:
            raise TimeoutError('watch did not reach running state')

        # Let baseline idle DCMI samples accumulate (3s) before launching workload
        time.sleep(3)
        with (work / 'run.log').open('w') as log:
            run('docker', 'exec', '-u', f'{host_uid}:{host_gid}',
                '-e', 'HOME=/tmp/fp-home', '-e', f'USER={host_user}',
                '-e', 'HF_HUB_OFFLINE=1', '-e', 'TRANSFORMERS_OFFLINE=1',
                '-e', 'OMP_NUM_THREADS=4', '-e', 'ASCEND_RT_VISIBLE_DEVICES=0',
                container, 'bash', '-euo', 'pipefail', '-c',
                'cd /workspace/shared && '
                'python3 -m flagprof run task.yaml --check > /workspace/shared/check.log && '
                'python3 -m flagprof run task.yaml --dry-run --json > /workspace/shared/dry-run.json && '
                'python3 -m flagprof run task.yaml --out /workspace/shared/job --json --progress plain > /workspace/shared/workflow.json',
                stdout=log, stderr=subprocess.STDOUT, timeout=1200)
        # Allow post-task idle DCMI tail samples (3s)
        time.sleep(3)
        watch_proc.send_signal(signal.SIGTERM)
        watch_proc.wait(timeout=30)
        watch_proc = None
        if watch_log:
            watch_log.close()
            watch_log = None

        # Verify T04-T08 on host using fixed FlagPerf package
        sys.path.insert(0, str(CASE / 'scripts'))
        import verify as verify_mod
        result['metrics'] = verify_mod.verify(work, die, fp_py)
        for test in result['tests']:
            if test != 'T09':
                result['tests'][test] = 'pass'
        result['stage'] = 'T09'
    finally:
        if watch_proc is not None and watch_proc.poll() is None:
            watch_proc.send_signal(signal.SIGTERM)
            try:
                watch_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                watch_proc.kill()
                watch_proc.wait()
        if watch_log is not None:
            watch_log.close()
        with (work / 'down.log').open('w') as log:
            subprocess.run(['docker', 'rm', '-f', container], stdout=log, stderr=subprocess.STDOUT)
            cleanup_probes(work)
        left = run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.case-run={work}').split()
        if left:
            raise RuntimeError('container not removed')
        result['container_removed'] = True
        for _ in range(20):
            after, _ = devices(work / 'after.log')
            if all(not after[i]['processes'] and after[i]['hbm_mb'] <= d['hbm_mb'] + 128
                   and after[i]['health'] == 'OK' and not after[i]['core'] for i, d in before.items()):
                result['after'] = {i: after[i] for i in before}
                result['tests']['T09'] = 'pass'
                break
            time.sleep(3)
        else:
            raise RuntimeError('device did not return to idle')


def count(result):
    items = list(result['tests'].values())
    result['counts'] = dict(total=len(items), passed=items.count('pass'), failed=items.count('fail'),
                            errors=items.count('error'), skipped=items.count('skip'))
    if items and set(items) == {'pass'}:
        result['result'] = 'PASS'


def main():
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
        mode='host-dcmi-container-infer',
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        flagperf=VERSIONS['flagperf'],
        result='FAIL',
        criteria='REPORT.md#criteria',
        image=SPEC['image'],
        env=dict(dir=SPEC['dir'], mounted_repos=SPEC['mounted_repos'], baked_packages=SPEC['baked_packages']),
        tests=tests,
    )
    budget = [None]
    rejected = set()
    work = Path(tempfile.mkdtemp(prefix=time.strftime('telemetry-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
    print('telemetry', work, flush=True)
    result.update(log_directory=work.name, stage='T01')
    try:
        env = prepare(work)
        tests['T01'] = 'pass'
        result['stage'] = 'T02'
        before = select_one_die(work, rejected, budget)
        execute(work, env, before, result)
        result.pop('stage')
        rc = 0
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        trace = work / 'stage'
        stage_name = trace.read_text().strip() if trace.exists() else result['stage']
        if result['stage'] == 'T09' or stage_name == 'T09' or ('before' in result and tests['T09'] != 'pass'):
            stage_name = 'T09'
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
