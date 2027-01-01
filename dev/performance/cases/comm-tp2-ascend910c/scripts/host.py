"""Stage a private copy of locked ascend-train-comm/v4/env/v0 and run F04 TP2 communication verification."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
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


def ensure_accelerate_wheel(work):
    extra = VERSIONS['runner_extras']['accelerate']
    expected_sha = extra['sha256']
    filename = extra['filename']
    candidates = []
    if os.environ.get('FLAGPERF_ACCELERATE_WHEEL'):
        candidates.append(Path(os.environ['FLAGPERF_ACCELERATE_WHEEL']))
    candidates.append(Path('/tmp/r3-wheels') / filename)
    for path in candidates:
        if path.is_file():
            if sha256_file(path) != expected_sha:
                raise ValueError(f'accelerate wheel sha256 mismatch: {path}')
            dest = work / 'comm' / filename
            shutil.copyfile(path, dest)
            return dest
    dest_dir = work / 'wheel-dl'
    dest_dir.mkdir(parents=True, exist_ok=True)
    run(sys.executable, '-m', 'pip', 'download', '--no-deps', '--only-binary=:all:',
        '-d', str(dest_dir), f"accelerate=={extra['version']}", timeout=180)
    downloaded = dest_dir / filename
    if not downloaded.is_file() or sha256_file(downloaded) != expected_sha:
        raise ValueError(f'downloaded accelerate wheel missing or sha256 mismatch: {downloaded}')
    dest = work / 'comm' / filename
    shutil.copyfile(downloaded, dest)
    return dest


def prepare(work):
    team = work / 'runtime-team'
    comm = work / 'comm'
    comm.mkdir()
    for name, digest in SPEC['sha256'].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        if sha256_file(dest) != digest:
            raise ValueError('team file changed: ' + name)
    for name, sha in SPEC['mounted_repos'].items():
        if name == 'FlagCX':
            repo = (os.environ.get('COMM_FLAGCX') or os.environ.get('ORACLE_FLAGCX')
                    or os.environ.get('PROFILE_FLAGCX') or ROOT / name)
        else:
            repo = ROOT / name
        target = team / name
        run('git', 'clone', '-qn', '--no-hardlinks', str(repo), str(target))
        origin = run('git', '-C', str(repo), 'remote', 'get-url', 'origin').strip()
        run('git', '-C', str(target), 'remote', 'set-url', 'origin', origin)
        run('git', '-C', str(target), 'checkout', '-q', '--detach', sha)
        if run('git', '-C', str(target), 'status', '--porcelain'):
            raise ValueError('unclean mount: ' + name)
    archive = work / 'source.tar'
    run('git', '-C', str(ROOT / 'FlagPerf'), 'archive', '-o', str(archive),
        VERSIONS['flagperf'], 'inference', 'LICENSE.md')
    run('tar', '-xf', str(archive), '-C', str(comm))
    save(comm / 'versions.json', VERSIONS)
    for src in (CASE / 'scripts').iterdir():
        if src.is_file():
            shutil.copyfile(src, comm / src.name)
    ensure_accelerate_wheel(work)
    models = Path(os.environ.get('FLAGRT_MODELS_DIR', ROOT.parent / 'models')).resolve()
    if not (models / 'Qwen3-Embedding-0.6B/model.safetensors').is_file():
        raise ValueError('missing Qwen3-Embedding-0.6B in ' + str(models))
    image = SPEC['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')
    return dict(os.environ, FLAGRT_MODELS_DIR=str(models), WORKSPACE_ROOT=str(team),
                FLAGRT_WORKSPACE_ROOT=str(team), COMPOSE_PROJECT_NAME='fc-' + work.name.lower())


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


def select_two_dies(work, rejected, budget):
    while True:
        before, pids = devices(work / 'before.log')
        free = sorted(i for i, d in before.items() if i not in rejected and d['health'] == 'OK'
                      and not d['processes'] and not d['core'] and d['hbm_mb'] < 4096)
        # Prefer same-card die pair (2k, 2k+1), fallback to any two free dies.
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


def cleanup_probes(work):
    for pid in run('docker', 'ps', '-aq', '--filter', f'label=io.flagrt.device-probe={work}').split():
        subprocess.run(['docker', 'rm', '-f', pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def execute(work, env, before, result):
    team = work / 'runtime-team'
    comm = work / 'comm'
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
        f"      - {env['FLAGRT_MODELS_DIR']}:/workspace/models:ro\n"
    )
    compose = ['docker', 'compose', '-p', project, '-f', str(folder / 'docker-compose.yml'), '-f', str(override)]
    result['before'] = before
    result['stage'] = 'T02'
    try:
        with (work / 'up.log').open('w') as log:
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
        result['stage'] = 'T03'
        run('docker', 'cp', str(comm), container + ':/tmp/')
        try:
            with (work / 'run.log').open('w') as log:
                run('docker', 'exec', container, 'bash', '/tmp/comm/run_comm.sh',
                    str(dies[0]), str(dies[1]), stdout=log, stderr=subprocess.STDOUT, timeout=2400)
        finally:
            run('docker', 'cp', container + ':/tmp/comm/.', str(comm) + '/', timeout=600)
        result['metrics'] = json.loads((comm / 'metrics.json').read_text())
        for test in result['tests']:
            if test != 'T10':
                result['tests'][test] = 'pass'
        result['stage'] = 'T10'
    finally:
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
                result['tests']['T10'] = 'pass'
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
    tests = {'T%02d' % i: 'skip' for i in range(1, 11)}
    result = dict(
        schema='flagrt.case-summary/v1',
        case=CASE.name,
        mode='train-tp2',
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        flagperf=VERSIONS['flagperf'],
        result='FAIL',
        criteria='REPORT.md#criteria',
        image=SPEC['image'],
        env=dict(dir=SPEC['dir'], mounted_repos=SPEC['mounted_repos'], baked_packages=SPEC['baked_packages']),
        runner_extras=VERSIONS['runner_extras'],
        tests=tests,
    )
    budget = [None]
    rejected = set()
    work = Path(tempfile.mkdtemp(prefix=time.strftime('comm-tp2-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
    print('comm-tp2', work, flush=True)
    result.update(log_directory=work.name, stage='T01')
    try:
        env = prepare(work)
        tests['T01'] = 'pass'
        result['stage'] = 'T02'
        before = select_two_dies(work, rejected, budget)
        execute(work, env, before, result)
        result.pop('stage')
        rc = 0
    except (Exception, KeyboardInterrupt):
        traceback.print_exc()
        trace = work / 'comm/stage'
        stage_name = trace.read_text().strip() if trace.exists() else result['stage']
        if result['stage'] == 'T10' or stage_name == 'T10' or ('before' in result and tests['T10'] != 'pass'):
            stage_name = 'T10'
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
