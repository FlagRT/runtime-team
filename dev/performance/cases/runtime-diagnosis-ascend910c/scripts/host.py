"""Stage a private copy of the locked team environment and run runtime diagnosis verification."""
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
VERSIONS = json.loads((CASE.parents[1] / 'delivery/ascend910c-oracle-diag-r2/versions.json').read_text())
SPEC = VERSIONS['environments']['native']
EVIDENCE = CASE / 'evidence'


def run(*args, **opts):
    return subprocess.run(args, check=True, text=True, stdout=opts.pop('stdout', subprocess.PIPE),
                          timeout=opts.pop('timeout', 120), **opts).stdout


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def prepare(work):
    team = work / 'runtime-team'
    diag = work / 'diag'
    diag.mkdir()
    empty_models = work / 'empty-models'
    empty_models.mkdir()
    for name, digest in SPEC['sha256'].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
            raise ValueError('team file changed: ' + name)
    for name, sha in SPEC['mounted_repos'].items():
        repo = ROOT / name
        target = team / name
        run('git', 'clone', '-qn', '--no-hardlinks', repo, target)
        origin = run('git', '-C', repo, 'remote', 'get-url', 'origin').strip()
        run('git', '-C', target, 'remote', 'set-url', 'origin', origin)
        run('git', '-C', target, 'checkout', '-q', '--detach', sha)
        if run('git', '-C', target, 'status', '--porcelain'):
            raise ValueError('unclean mount: ' + name)
    archive = work / 'source.tar'
    run('git', '-C', ROOT / 'FlagPerf', 'archive', '-o', archive,
        VERSIONS['flagperf'], 'inference', 'LICENSE.md')
    run('tar', '-xf', archive, '-C', diag)
    save(diag / 'versions.json', VERSIONS)
    for src in (CASE / 'scripts').iterdir():
        if src.is_file():
            shutil.copyfile(src, diag / src.name)
    image = SPEC['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')
    if 'digest' in image:
        digests = json.loads(run('docker', 'image', 'inspect', '-f', '{{json .RepoDigests}}', image['ref']))
        if digests and not any(s.endswith('@' + image['digest']) for s in digests):
            raise ValueError('image registry digest mismatch')
    return dict(os.environ, FLAGRT_MODELS_DIR=str(empty_models), WORKSPACE_ROOT=str(team),
                FLAGRT_WORKSPACE_ROOT=str(team), COMPOSE_PROJECT_NAME='fd-' + work.name.lower())


def devices(path):
    output = run('npu-smi', 'info', timeout=20)
    path.write_text(output)
    dies, mapping = {}, {}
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
            dies[int(die)] = dict(health=health, core=int(fields[3].split()[0]),
                                  hbm_mb=int(hbm[1]), processes=0)
        elif len(pair) == 2 and fields[2].isdigit():
            dies[mapping[tuple(pair)]]['processes'] += 1
    if not dies or 'Process id' not in output:
        raise ValueError('unknown npu-smi output')
    return dies


def idle_allowlist():
    raw = os.environ.get('FLAGPERF_IDLE_CONTAINERS', '')
    return {item.strip() for item in raw.split(',') if item.strip()}


def occupied():
    allow = idle_allowlist()
    for name in run('docker', 'ps', '--format', '{{.Names}}').splitlines():
        if name in allow:
            rows = run('docker', 'top', name, '-eo', 'pid,comm').splitlines()[1:]
            if rows and all(row.split()[1] == 'sleep' for row in rows):
                continue
        info = json.loads(run('docker', 'inspect', name))[0]
        host = info['HostConfig']
        if (host['Privileged'] or any('davinci' in d['PathOnHost'] for d in host['Devices'] or [])
                or any(s.startswith('ASCEND_VISIBLE_DEVICES=') for s in info['Config']['Env'] or [])
                or any('davinci' in m['Source'] or m['Source'] == '/dev' for m in info['Mounts'])):
            return True
    return False


def select(work, rejected, budget):
    while True:
        before = devices(work / 'before.log')
        free = sorted(i for i, d in before.items() if i not in rejected and d['health'] == 'OK'
                      and not d['processes'] and not d['core'] and d['hbm_mb'] < 4096)
        if free and not occupied():
            return {free[0]: before[free[0]]}
        if budget[0] is None:
            budget[0] = time.monotonic() + 1800
            print('Waiting for available devices (up to 30 min)', flush=True)
        left = budget[0] - time.monotonic()
        if left <= 0:
            raise TimeoutError('no available device window')
        time.sleep(min(60, left))
        rejected.clear()


def containers(project):
    return run('docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=' + project).split()


def execute(work, env, before, result):
    team = work / 'runtime-team'
    diag = work / 'diag'
    folder = team / SPEC['dir']
    name = SPEC['container']
    die, = list(before)
    env.update(INFER_DIE=str(die))
    project = env['COMPOSE_PROJECT_NAME']
    if containers(project) or name in run('docker', 'ps', '-a', '--format', '{{.Names}}').splitlines():
        raise ValueError('compose name already in use')
    result['before'] = before
    result['stage'] = 'T02'
    try:
        with (work / 'up.log').open('w') as log:
            run('bash', team / 'dev/lib/up.sh', folder, '--strict', cwd=team, env=env,
                stdout=log, stderr=subprocess.STDOUT, timeout=1800)
        cid, = containers(project)
        if run('docker', 'inspect', '-f', '{{.Image}}', cid).strip() != SPEC['image']['id']:
            raise ValueError('running image changed')
        for _ in range(300):
            if run('docker', 'exec', cid, 'cat', '/proc/1/comm').strip() == 'sleep':
                break
            time.sleep(2)
        else:
            raise TimeoutError('editable install incomplete')
        result['tests']['T02'] = 'pass'
        result['strict'] = 'pass'
        result['stage'] = 'T03'
        run('docker', 'cp', diag, cid + ':/tmp/')
        try:
            with (work / 'run.log').open('w') as log:
                run('docker', 'exec', '-e', 'ASCEND_RT_VISIBLE_DEVICES=0', cid, 'bash',
                    '/tmp/diag/run_diagnosis.sh', str(die), stdout=log,
                    stderr=subprocess.STDOUT, timeout=1200)
        finally:
            run('docker', 'cp', cid + ':/tmp/diag/.', str(diag) + '/', timeout=300)
        result['metrics'] = json.loads((diag / 'metrics.json').read_text())
        for test in result['tests']:
            if test != 'T09':
                result['tests'][test] = 'pass'
        result['stage'] = 'T09'
    finally:
        with (work / 'down.log').open('w') as log:
            if containers(project):
                run('docker', 'compose', '-f', folder / 'docker-compose.yml', 'down',
                    cwd=team, env=env, stdout=log, stderr=subprocess.STDOUT)
        if containers(project):
            raise RuntimeError('container not removed')
        result['container_removed'] = True
        for _ in range(20):
            after = devices(work / 'after.log')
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
        mode='native',
        executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        flagperf=VERSIONS['flagperf'],
        result='FAIL',
        criteria='REPORT.md#criteria',
        image=SPEC['image'],
        env=dict(dir=SPEC['dir'], mounted_repos=SPEC['mounted_repos']),
        tests=tests,
    )
    path = EVIDENCE / 'summary.json'
    budget = [None]
    rejected = set()
    while True:
        work = Path(tempfile.mkdtemp(prefix=time.strftime('runtime-diagnosis-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
        print('native', work, flush=True)
        result.update(log_directory=work.name, stage='T01')
        try:
            env = prepare(work)
            tests['T01'] = 'pass'
            result['stage'] = 'T02'
            before = select(work, rejected, budget)
            execute(work, env, before, result)
            result.pop('stage')
            rc = 0
        except (Exception, KeyboardInterrupt):
            traceback.print_exc()
            trace = work / 'diag/stage'
            stage = trace.read_text().strip() if trace.exists() else result['stage']
            if result['stage'] == 'T09' or stage == 'T09' or ('before' in result and tests['T09'] != 'pass'):
                stage = 'T09'
            log = work / ('up.log' if stage == 'T02' else 'run.log')
            if log.exists() and stage in ('T02', 'T03') and tests['T09'] == 'pass' and re.search(
                    r'EBUSY|device is used|device or resource busy', log.read_text(), re.I):
                if budget[0] is not None and time.monotonic() >= budget[0]:
                    result['stage'] = 'T02'
                    tests['T02'] = 'error'
                    rc = 2
                    break
                rejected.update(before)
                tests.update(dict.fromkeys(tests, 'skip'))
                for key in ('before', 'after'):
                    result.pop(key, None)
                continue
            result['stage'] = stage
            rc = 2 if stage in ('T01', 'T02') else 1
            tests[stage] = 'error' if rc == 2 else 'fail'
        break
    result['exit_code'] = rc
    result['state'] = {0: 'completed', 1: 'failed', 2: 'blocked'}[rc]
    count(result)
    save(work / 'summary.json', result)
    print('summary:', work / 'summary.json', flush=True)
    if args.update_evidence:
        save(path, result)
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
