"""Run one P800 acceptance case in a private copy of a strict team environment."""
import argparse
from contextlib import nullcontext
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

from guard import ResourceWatch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCK = json.loads((HERE / 'versions.json').read_text())
FP = Path(os.environ.get('FLAGPERF_ROOT', ROOT / 'FlagPerf')).resolve()
MODEL = 'Qwen3-Embedding-0.6B'
PREFIX = '/root/miniconda/envs/python310_torch29_cuda'
BASE_CASES = ('base-benchmark', 'toolkit')
DUAL = ('comm-tp2', *BASE_CASES)


def stamp():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(1 << 20), b''):
            h.update(part)
    return h.hexdigest()


def run(args, *, log=None, timeout=120, check=True, env=None):
    p = subprocess.run(args, capture_output=True, text=True, errors='replace',
                       env=env, timeout=timeout)
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(p.stdout + p.stderr)
    if check and p.returncode:
        raise RuntimeError(f'{args[0]} rc={p.returncode} log={log} {(p.stdout + p.stderr)[-1300:]}')
    return p


def verify_checkout(repo, commit):
    git = ['git', '--no-optional-locks', '-C', repo]
    if (run(git + ['rev-parse', 'HEAD']).stdout.strip() != commit or
            run(git + ['status', '--porcelain']).stdout.strip()):
        raise ValueError(f'expected clean {repo.name}@{commit}')


def select(rows, count, requested=None, *, toolkit=False):
    idle = {r['physical_id'] for r in rows if r['used_memory_mib'] == r['utilization_percent'] == 0}
    # Toolkit accepts an explicit single-host XRE pair after its P2P smoke test.
    # Keep the same-NUMA constraint for TP2 and Base communication.
    if (count == 2 and requested and len(requested) == 2 and requested[0] < requested[1]
            and (toolkit or requested[0] // 4 == requested[1] // 4) and set(requested) <= idle):
        return requested
    for i in sorted(idle, reverse=True):
        cards = list(range(i - count + 1, i + 1))
        if (cards[0] // 4 == i // 4 and set(cards) <= idle and
                (requested is None or cards == requested)):
            return cards
    raise RuntimeError('no eligible idle P800 device set')


def query(cards, work, label):
    from base.vendors.kunlunxin import preflight
    rows = preflight.machine_inventory(run(['xpu-smi', '-m'], log=work / (label + '.smi')).stdout)
    inventory = {r['physical_id']: r for r in rows}
    result = []
    for card in cards:
        raw = run(['xpu-smi', '-i', str(card), '-q'], log=work / f'{label}-{card}.txt').stdout
        bdf = inventory[card]['pci_bdf']
        info = preflight.query_record(raw, bdf)
        if 'P800 OAM' not in raw or info['health_status'] != 'observed-clean':
            raise RuntimeError(f'P800 model/health check failed: {card}')
        result.append(dict(info, model='P800', pci_bdf=bdf, physical_id=card))
    preflight.check_nodes(result)
    if len({d['uuid'] for d in result}) != len(cards):
        raise RuntimeError('duplicate UUID')
    return result


def idle(devices):
    return all(d['processes_empty'] and d['used_memory_mib'] == d['utilization_percent'] == 0
               for d in devices)


class Context:
    python = PREFIX + '/bin/python'
    root = ROOT
    fp = FP

    def __init__(self, folder, args, group, work):
        self.case = folder.name.removesuffix('-kunlunxin')
        self.scripts = folder / 'scripts'
        self.full_matrix = args.full_matrix
        self.group = group
        self.work = work
        self.container = 'fp-' + work.parent.name.lower().replace('_', '-') + '-' + group
        self.spec = LOCK['environments']['native' if group == 'native' else 'runtime']
        self.environment = dict(os.environ, COMPOSE_PROJECT_NAME=self.container,
                                FLAGRT_WORKSPACE_ROOT=str(ROOT), WORKSPACE_ROOT=str(ROOT),
                                FLAGRT_MODELS_DIR=str(Path(os.getenv('FLAGRT_MODELS_DIR', ROOT.parent / 'models')).resolve()))
        self.env = work.parent / ('strict-' + group) / self.spec['dir']
        self.compose = self.env / 'docker-compose.yml'
        self.started = False
        self.lease = None

    def exec(self, argv, log='run.log', timeout=1800, check=True, user=None):
        args = ['docker', 'exec', '-w', '/case/scripts']
        if user:
            args += ['-u', str(user)]
        return run(args + [self.container, *argv], log=self.work / log if log else None,
                   timeout=timeout, check=check)

    def prepare(self, cards):
        import yaml

        verify_checkout(FP, LOCK['flagperf'])
        for path, expected in {**LOCK['shared'], **self.spec['sha256']}.items():
            if sha(ROOT / path) != expected:
                raise RuntimeError('frozen input changed: ' + path)
        for repo, ref in self.spec['mounted_repos'].items():
            verify_checkout(ROOT / repo, ref)
        models = Path(self.environment['FLAGRT_MODELS_DIR'])
        if self.case not in (*BASE_CASES, 'operation', 'runtime-diagnosis'):
            if sha(models / MODEL / 'model.safetensors') != LOCK['model_sha256']:
                raise RuntimeError('model hash mismatch')
        sys.path[:0] = [str(FP), str(FP / 'base')]
        from base.vendors.kunlunxin.preflight import machine_inventory
        from base.executors.common import DeviceLease
        run(['docker', 'ps', '--format', '{{.Names}} {{.Image}}'], log=self.work / 'containers-before.txt')
        rows = machine_inventory(run(['xpu-smi', '-m']).stdout)
        self.cards = select(rows, 2 if self.case in DUAL else 1, cards, toolkit=self.case == 'toolkit')
        self.devices = query(self.cards, self.work, 'before')
        self.uuids = [d['uuid'] for d in self.devices]
        if self.case not in BASE_CASES:
            self.lease = DeviceLease([], run_id=self.container, kind=self.case,
                                     resource_keys=['kunlunxin/' + u for u in self.uuids],
                                     compatibility_paths=[Path('/tmp') / f'flagperf-p800-{u}.lock' for u in self.uuids])
            self.lease.acquire()
            save(self.work / 'lease.json', self.lease.record())
        if not idle(self.devices) or not idle(query(self.cards, self.work, 'locked')):
            raise RuntimeError('device already occupied')
        identity = self.work / 'identity.json'
        save(identity, dict(source='xpu-smi', devices=self.devices))
        shutil.copytree(ROOT / self.spec['dir'], self.env, ignore=shutil.ignore_patterns('.last-check.json'))
        shutil.copyfile((ROOT / self.spec['dir']).parents[1] / 'image.baseline.yaml',
                        self.env.parents[1] / 'image.baseline.yaml')
        spec = yaml.safe_load(self.compose.read_text())
        spec['name'] = self.container
        service, = spec['services'].values()
        service['container_name'] = self.container
        service['volumes'] += [
            f'{self.work}:/case/out:rw', f'{self.scripts}:/case/scripts:ro',
            f'{identity}:/case/identity.json:ro']
        variables = service['environment']
        variables.update(CUDA_VISIBLE_DEVICES=','.join(map(str, self.cards)),
                         FLAGPROF_P800_IDENTITY='/case/identity.json',
                         HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', OMP_NUM_THREADS='4',
                         PYTHONNOUSERSITE='1', PYTHONPATH='')
        if self.group != 'native':
            variables['VLLM_FL_PREFER'] = 'vendor'
        if self.case in ('runtime-diagnosis', 'telemetry'):
            lib = Path(os.getenv('FLAGPROF_TELEMETRY_LIBRARY', '/lib/x86_64-linux-gnu/libxpunvidia-ml.so')).resolve(strict=True)
            service['volumes'].append(f'{lib}:/case/lib/libxpunvidia-ml.so:ro')
            variables['FLAGPROF_TELEMETRY_LIBRARY'] = '/case/lib/libxpunvidia-ml.so'
            save(self.work / 'library.json', dict(library=lib.name, sha256=sha(lib)))
        image_path = run(['docker', 'image', 'inspect', self.spec['image']['id'],
                          '-f', '{{json .Config.Env}}']).stdout
        image_env = dict(s.split('=', 1) for s in json.loads(image_path) if '=' in s)
        variables['PATH'] = PREFIX + '/bin:' + image_env['PATH']
        if 'XPU_EVENT_KL3_ENABLE' in image_env:
            raise RuntimeError('K-3 incompatible image')
        self.compose.write_text(yaml.safe_dump(spec, sort_keys=False))
        self.started = True
        run(['bash', ROOT / 'dev/lib/up.sh', self.env, '--strict'], env=self.environment,
            log=self.work / 'strict.log', timeout=300)
        for _ in range(15):
            actual, state, health = run(['docker', 'inspect', '-f',
                                         '{{.Image}} {{.State.Status}} {{.State.Health.Status}}',
                                         self.container]).stdout.strip().split()
            save(self.work / 'health.json', dict(image=actual, state=state, health=health, at=stamp()))
            if actual != self.spec['image']['id'] or state != 'running':
                raise RuntimeError('live image or state mismatch')
            if health == 'healthy':
                break
            time.sleep(1)
        else:
            raise RuntimeError('container health: ' + health)
        if self.case in BASE_CASES:
            self.down()
            return
        if self.case != 'operation':
            wheel_dir = Path(os.getenv('FLAGPERF_WHEEL_DIR', ROOT.parent))
            wheels = [LOCK['wheel']]
            if self.case == 'comm-tp2':
                found = self.exec([self.python, '-c', 'import accelerate; print(accelerate.__version__)'],
                                  'accelerate-check.log', check=False)
                if found.returncode:
                    wheels.append(LOCK['accelerate'])
            for wheel in wheels:
                whl = wheel_dir / wheel['filename']
                if sha(whl) != wheel['sha256']:
                    raise ValueError('wrong wheel: ' + whl.name)
                run(['docker', 'cp', whl, self.container + ':/tmp/'])
                self.exec([self.python, '-m', 'pip', 'install', '--no-index', '--no-deps',
                           '--no-cache-dir', '/tmp/' + whl.name], whl.name + '.log')
            self.exec([self.python, '/case/scripts/../out/check_device.py'], 'device.log')

    def down(self):
        if self.started:
            run(['docker', 'compose', '-f', self.compose, 'down', '--timeout', '10'],
                log=self.work / 'down.log', env=self.environment)
            self.started = False
            if run(['docker', 'ps', '-aq', '--filter', 'name=^/' + self.container + '$']).stdout.strip():
                raise RuntimeError('container still present')

    def cleanup(self):
        try:
            try:
                if self.started and ((self.work / 'device.json').exists() or self.case == 'operation'):
                    self.exec(['chown', '-hR', f'{os.getuid()}:{os.getgid()}', '/case/out'],
                              'ownership.log', timeout=300)
            finally:
                self.down()
            if hasattr(self, 'devices'):
                for _ in range(15):
                    after = query(self.cards, self.work, 'after')
                    if idle(after):
                        break
                    time.sleep(2)
                if not idle(after) or self.uuids != [d['uuid'] for d in after]:
                    raise RuntimeError('device identity changed or resource not idle after cleanup')
        finally:
            if self.lease:
                self.lease.release()


def execute(folder, args, group, work):
    work.mkdir()
    ctx = Context(folder, args, group, work)
    evidence = dict(group=group, started=stamp(), image=ctx.spec['image'], environment=ctx.spec['dir'],
                    checks={}, metrics={}, artifacts=[], limitations=[])
    try:
        shutil.copyfile(HERE / 'check_device.py', work / 'check_device.py')
        save(work / 'versions.json', LOCK)
        ctx.prepare(args.cards)
        evidence.update(devices=ctx.devices, compose_sha256=sha(ctx.compose))
        module = importlib.util.spec_from_file_location('case', ctx.scripts / 'case.py')
        sys.path.insert(0, str(ctx.scripts))
        case = importlib.util.module_from_spec(module)
        sys.modules['case'] = case
        module.loader.exec_module(case)
        watch = nullcontext() if ctx.case in BASE_CASES else ResourceWatch(ctx)
        with watch:
            result = case.run(ctx)
        if not result['checks'] or not all(type(v) is bool for v in result['checks'].values()):
            raise ValueError('case requires boolean checks')
        evidence.update(result)
        evidence['artifacts'].append('health.json')
        evidence['checks']['environment'] = True
    except Exception as exc:
        evidence['error'] = str(exc)[-1400:]
        evidence['checks']['execution'] = False
        (work / 'error.txt').write_text(traceback.format_exc())
        traceback.print_exc()
    finally:
        try:
            ctx.cleanup()
            evidence['checks']['cleanup'] = True
        except Exception as exc:
            evidence['checks']['cleanup'] = False
            evidence['cleanup_error'] = str(exc)
            traceback.print_exc()
    evidence['finished'] = stamp()
    save(work / 'result.json', evidence)
    return evidence


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('group', nargs='?', choices=['native', 'components'])
    parser.add_argument('--cards', type=lambda s: [int(v) for v in s.split(',')])
    parser.add_argument('--update-evidence', action='store_true', default=os.getenv('FLAGPERF_UPDATE_EVIDENCE') == '1')
    parser.add_argument('--full-matrix', action='store_true')
    args = parser.parse_args()
    folder = args.folder.resolve()
    name = folder.name.removesuffix('-kunlunxin')
    groups = {'profile': ['native', 'components'], 'oracle': ['native', 'components'],
              'runtime-diagnosis': ['native'], 'telemetry': ['native']}.get(name, ['runtime'])
    if (args.group and args.group not in groups) or (args.full_matrix and name != 'operation'):
        parser.error('invalid case mode')
    if args.group:
        groups = [args.group]
    root = Path(os.getenv('FLAGPERF_RUN_ROOT', tempfile.gettempdir())).resolve()
    job = Path(tempfile.mkdtemp(prefix=folder.name + '-', dir=root))
    print('work:', job, flush=True)
    data = dict(schema='flagrt.case-summary/v1', case=folder.name, flagperf=LOCK['flagperf'],
                runtime_team_base=LOCK['runtime_team_base'], executed_at=stamp(),
                mode='full-matrix' if args.full_matrix else '+'.join(groups), groups={})
    for group in groups:
        evidence = execute(folder, args, group, job / group)
        data['groups'][group] = evidence
        if 'error' in evidence or not evidence['checks']['cleanup']:
            break
        if len(groups) > 1:
            args.cards = [d['physical_id'] for d in evidence['devices']]
    tests = {g + '.' + k: 'pass' if v else 'fail' for g, e in data['groups'].items() for k, v in e['checks'].items()}
    error = any('error' in e for e in data['groups'].values()) or len(data['groups']) != len(groups)
    rc = 2 if error else int('fail' in tests.values())
    data.update(result=['PASS', 'FAIL', 'ERROR'][rc], tests=tests, finished=stamp(),
                counts=dict(total=len(tests), passed=list(tests.values()).count('pass')))
    save(job / 'summary.json', data)
    if args.update_evidence:
        dest = folder / 'evidence'
        if args.group and name in ('profile', 'oracle'):
            dest /= args.group
        save(dest / 'summary.json', data)
        if args.full_matrix:
            matrix = data['groups']['runtime']['metrics'].get('full-matrix')
            if matrix:
                save(dest / 'full_matrix_summary.json', matrix)
    print('overall:', data['result'], data['counts'], flush=True)
    return rc


def interrupt(signum, frame):
    # PollSelector catches InterruptedError and resumes waiting for docker exec.
    # Unwind the active command so that the owning context can stop its container.
    raise RuntimeError(f'signal {signum}')


if __name__ == '__main__':
    for sig in [signal.SIGINT, signal.SIGTERM, signal.SIGHUP]:
        signal.signal(sig, interrupt)
    sys.exit(main())
