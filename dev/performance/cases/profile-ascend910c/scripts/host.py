"""Stage a private copy of the locked team environment. Never switch shared checkouts."""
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
VERSIONS = json.loads((CASE.parents[1] / 'delivery/ascend910c-profile-r1/versions.json').read_text())
ENVS = VERSIONS['environments']
EVIDENCE = CASE / 'evidence'


def run(*args, **opts):
    return subprocess.run(args, check=True, text=True, stdout=opts.pop('stdout', subprocess.PIPE),
                          timeout=opts.pop('timeout', 120), **opts).stdout


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def prepare(work, spec):
    team = work / 'runtime-team'
    profile = work / 'profile'
    profile.mkdir()
    for name, digest in spec['sha256'].items():
        dest = team / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
            raise ValueError('team file changed: ' + name)
    for name, sha in spec['mounted_repos'].items():
        repo = os.environ.get('PROFILE_FLAGCX', ROOT / name) if name == 'FlagCX' else ROOT / name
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
    run('tar', '-xf', archive, '-C', profile)
    save(profile / 'versions.json', VERSIONS)
    for src in (CASE / 'scripts').iterdir():
        if src.is_file():
            shutil.copyfile(src, profile / src.name)
    models = Path(os.environ.get('FLAGRT_MODELS_DIR', ROOT.parent / 'models')).resolve()
    model = models / 'Qwen3-Embedding-0.6B'
    if not (model / 'model.safetensors').is_file():
        raise ValueError('missing Qwen3-Embedding-0.6B')
    image = spec['image']
    if run('docker', 'image', 'inspect', '-f', '{{.Id}}', image['ref']).strip() != image['id']:
        raise ValueError('image id mismatch')
    if 'digest' in image:
        digests = json.loads(run('docker', 'image', 'inspect', '-f', '{{json .RepoDigests}}', image['ref']))
        if digests and not any(s.endswith('@' + image['digest']) for s in digests):
            raise ValueError('image registry digest mismatch')
    return dict(os.environ, FLAGRT_MODELS_DIR=str(models), WORKSPACE_ROOT=str(team),
                FLAGRT_WORKSPACE_ROOT=str(team), COMPOSE_PROJECT_NAME='fp-' + work.name.lower())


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


def select(work, count, rejected, budget):
    while True:
        before = devices(work / 'before.log')
        free = sorted(i for i, d in before.items() if i not in rejected and d['health'] == 'OK'
                      and not d['processes'] and not d['core'] and d['hbm_mb'] < 4096)
        if len(free) >= count and not occupied():
            return {i: before[i] for i in free[:count]}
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


def execute(work, mode, spec, env, before, result):
    team = work / 'runtime-team'
    profile = work / 'profile'
    folder = team / spec['dir']
    name = spec['container']
    dies = list(before)
    env.update(INFER_DIE=str(dies[0]), TRAIN_DIE_A=str(dies[0]), TRAIN_DIE_B=str(dies[-1]))
    project = env['COMPOSE_PROJECT_NAME']
    if containers(project) or name in run('docker', 'ps', '-a', '--format', '{{.Names}}').splitlines():
        raise ValueError('compose name already in use')
    result['before'] = before
    result['stage'] = 'T02'
    try:
        with (work / 'up.log').open('w') as log:
            run('bash', team / 'dev/lib/up.sh', folder, '--strict', cwd=team, env=env,
                stdout=log, stderr=subprocess.STDOUT, timeout=2200)
        cid, = containers(project)
        if run('docker', 'inspect', '-f', '{{.Image}}', cid).strip() != spec['image']['id']:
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
        run('docker', 'cp', profile, cid + ':/tmp/')
        try:
            with (work / 'run.log').open('w') as log:
                run('docker', 'exec', '-e', 'ASCEND_RT_VISIBLE_DEVICES=0', cid, 'bash',
                    '/tmp/profile/run_profile.sh', mode, str(dies[0]), stdout=log,
                    stderr=subprocess.STDOUT, timeout=3000)
        finally:
            run('docker', 'cp', cid + ':/tmp/profile/.', str(profile) + '/', timeout=300)
        result['metrics'] = json.loads((profile / 'metrics.json').read_text())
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


def summary(mode, tests):
    return dict(schema='flagrt.case-summary/v1', case=CASE.name, mode=mode,
                executed_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                flagperf=VERSIONS['flagperf'], result='FAIL', tests=tests)


def count(result):
    items = list(result['tests'].values())
    result['counts'] = dict(total=len(items), passed=items.count('pass'), failed=items.count('fail'),
                            errors=items.count('error'), skipped=items.count('skip'))
    if items and set(items) == {'pass'}:
        result['result'] = 'PASS'


def check(mode, budget, update_evidence=False):
    spec = ENVS[mode]
    tests = {'T%02d' % i: 'skip' for i in range(1, 10 + int(mode == 'components'))}
    result = summary(mode, tests)
    result.update(image=spec['image'], env=dict(dir=spec['dir'], mounted_repos=spec['mounted_repos']))
    path = EVIDENCE / mode / 'summary.json'
    rejected = set()
    while True:
        work = Path(tempfile.mkdtemp(prefix=time.strftime('profile-ascend910c-%Y%m%d-%H%M%S-'), dir='/tmp'))
        print(mode, work, flush=True)
        result.update(log_directory=work.name, stage='T01')
        try:
            env = prepare(work, spec)
            tests['T01'] = 'pass'
            result['stage'] = 'T02'
            before = select(work, 1 + int(mode == 'components'), rejected, budget)
            execute(work, mode, spec, env, before, result)
            result.pop('stage')
            rc = 0
        except (Exception, KeyboardInterrupt):
            traceback.print_exc()
            trace = work / 'profile/stage'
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
    if update_evidence:
        save(path, result)
    return result, work / 'summary.json'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', nargs='?', default='both', choices=['both', *ENVS])
    parser.add_argument('--update-evidence', action='store_true',
                        default=os.environ.get('FLAGPERF_UPDATE_EVIDENCE') == '1',
                        help='Write verification summaries back into tracked evidence/ directory')
    args = parser.parse_args()
    lock = open('/tmp/flagperf-910c-%d.lock' % os.getuid(), 'a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    modes = list(ENVS) if args.mode == 'both' else [args.mode]
    total = summary(args.mode, {m + '.T%02d' % i: 'skip' for m in modes
                               for i in range(1, 10 + int(m == 'components'))})
    total['criteria'] = 'REPORT.md#criteria'
    total['environments'] = {m: ENVS[m] for m in modes}
    path = EVIDENCE / 'summary.json'
    budget = [None]
    rc = 0
    run_summaries = []
    for mode in modes:
        row, sub_summary = check(mode, budget, update_evidence=args.update_evidence)
        run_summaries.append(str(sub_summary))
        total['tests'].update({mode + '.' + k: v for k, v in row['tests'].items()})
        rc = row['exit_code']
        if rc:
            break
    count(total)
    total.update(exit_code=rc, summaries=[m + '/summary.json' for m in modes
                                        if total['tests'][m + '.T01'] != 'skip'])
    tmp_summary = Path('/tmp') / (time.strftime('profile-ascend910c-summary-%Y%m%d-%H%M%S-') + str(os.getpid()) + '.json')
    save(tmp_summary, total)
    print('summary:', tmp_summary, flush=True)
    if args.update_evidence:
        save(path, total)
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
