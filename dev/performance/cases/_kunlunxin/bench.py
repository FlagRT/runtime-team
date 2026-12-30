"""B1, B2 and O1 use the same audited P800 declarations in private clones."""
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import UUID

TREE = '80cac07d445c59c9a1115f8e8bd30ca21271ebe2'
IMAGE_ID = 'sha256:c7f5fae7901279096d0df971222564b86b8133a342929179a54f3b28dc0d2d5d'
V3 = Path('dev/images/kunlun-operator-runtime/v3')
CONFIG = Path('base/configs/kunlunxin_p800_team_v3.yaml')
VENDOR = Path('base/vendors/kunlunxin/xpytorch_2.9_p800_team_v3')
PROFILE = Path('operation/vendors/kunlunxin/profiles/p800-xpytorch29-v3.json')
EVIDENCE = ['environment.json']


def require(value, message):
    if not value:
        raise RuntimeError(message)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def output(*args, timeout=30):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE,
                          timeout=timeout, umask=0o022).stdout.strip()


def uuid(value):
    return str(UUID(value.lower().removeprefix('gpu-')))


def driver(ctx):
    observations = []
    for card, expected in zip(ctx.cards, ctx.uuids, strict=True):
        raw = output('xpu-smi', '-i', str(card), '-q')
        (ctx.work / f'device-{card}.txt').write_text(raw + '\n')
        def field(label):
            values = re.findall(rf'^[ \t]*{label}[ \t]*:[ \t]*(\S+)[ \t]*$', raw, re.M)
            require(len(values) == 1, f'Card {card}: ambiguous {label}')
            return values[0]
        require(uuid(field('XPU UUID')) == uuid(expected), f'Card {card}: changed UUID')
        require(not any(map(int, re.findall(r'DRAM Uncorrectable\s*:\s*(\d+)', raw))),
                f'Card {card}: uncorrectable ECC')
        observations.append(dict(driver=field('Driver Version'), xpu_smi_runtime=field('XPU-RT Version')))
    require(observations and all(row == observations[0] for row in observations), 'Inconsistent driver')
    return observations[0]


def verify_declarations(repo, image, host, flag_gems, operation):
    """Verify native v3 FlagPerf profiles match host/image identity without mutating FlagPerf."""
    manifest = VENDOR / 'image-manifest.json'
    stack = VENDOR / 'stack.lock.yaml'
    paths = [CONFIG, manifest, stack] + ([PROFILE] if operation else [])
    data = {p: read(repo / p) for p in paths}
    require(data[CONFIG]['image'] == image['image']
            and data[CONFIG]['runtime_profile'] == VENDOR.name, 'Base v3 config mismatch')
    for key in (manifest, stack):
        record = data[key]
        require(record.get('release_stage') == 'candidate' and record.get('validated') is False,
                f'{key}: expected candidate runtime declaration')
    for field in ('image', 'image_id', 'repo_digests', 'created'):
        require(data[manifest].get(field) == image.get(field), f'Manifest {field} mismatch')
    require(data[stack].get('host_observed') == host, 'Host driver/runtime mismatch vs stack lock')
    require(data[stack]['packages'].get('flag-gems') == flag_gems, 'Stack lock flag-gems mismatch')
    if operation:
        require(data[PROFILE].get('image') == image['image']
                and data[PROFILE].get('image_id') == image['image_id']
                and data[PROFILE]['packages'].get('flag-gems') == flag_gems
                and data[PROFILE].get('execution_status') == 'candidate-runtime',
                'Operation v3 profile mismatch')
    return {str(p): digest(repo / p) for p in paths}


def prepare(ctx, *, operation=False):
    import yaml

    baseline = ctx.root / V3 / 'image.baseline.yaml'
    v3 = yaml.safe_load(baseline.read_text())
    ref = v3['image']['ref']
    inspected, = json.loads(output('docker', 'image', 'inspect', ref))
    require(inspected['Id'] == v3['image']['id'] == IMAGE_ID and inspected['Architecture'] == 'amd64'
            and inspected['Os'] == 'linux', 'Expected the pinned Linux/amd64 v3 image')
    image = dict(image=ref, image_id=IMAGE_ID, repo_digests=inspected['RepoDigests'], created=inspected['Created'])
    host = driver(ctx)
    repo = ctx.work / 'FlagPerf'
    head = output('git', '-C', ctx.fp, 'rev-parse', 'HEAD')
    require(output('git', '-C', ctx.fp, 'rev-parse', 'HEAD^{tree}') == TREE, 'FlagPerf source tree drift')
    # Avoid sharing hard links with the frozen source. The CLI captures Git identity itself.
    output('git', 'clone', '--quiet', '--no-local', '--depth=1', '--no-tags', ctx.fp, repo, timeout=300)
    require(output('git', '-C', repo, 'rev-parse', 'HEAD') == head
            and not output('git', '-C', repo, 'status', '--porcelain'), 'Unexpected clone state')
    declarations = verify_declarations(repo, image, host, v3['baked_repos']['FlagGems']['version'], operation)
    require(not output('git', '-C', repo, 'status', '--porcelain'), 'Unexpected source delta')
    write(ctx.work / 'environment.json', dict(head=head, tree=TREE, image=image, host=host,
          baseline_sha256=digest(baseline), declarations=declarations, patched=False,
          cards=ctx.cards, uuids=ctx.uuids))
    if not operation:
        from bench_scratch import scratch_root
        results = ctx.work / 'results'
        if scratch_root() is None:
            private_results(results)
        else:
            results.mkdir(mode=0o700)
    return repo


def private_results(path):
    """Let the unprivileged host and cap-dropped container share only new evidence."""
    path.mkdir(mode=0o700)
    if os.getuid() == 0:
        return
    # libacl constants from sys/acl.h. Set only ACL_TYPE_DEFAULT on the private parent.
    lib = ctypes.CDLL('libacl.so.1', use_errno=True)
    lib.acl_from_text.argtypes = [ctypes.c_char_p]
    lib.acl_from_text.restype = ctypes.c_void_p
    lib.acl_set_file.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]
    lib.acl_free.argtypes = [ctypes.c_void_p]
    acl = lib.acl_from_text(f'u::rwx,u:0:rwx,u:{os.getuid()}:rwx,g::---,m::rwx,o::---'.encode())
    try:
        if not acl or lib.acl_set_file(os.fsencode(path), 0x4000, acl) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), path)
    finally:
        if acl:
            lib.acl_free(acl)


def base(ctx, name, args, *, plan=False):
    """The native CLI owns the device lease, monitor, deadline, teardown and postflight."""
    repo = ctx.work / 'FlagPerf'
    cmd = [sys.executable, '-B', 'base/run.py', *map(str, args), '--config', str(repo / CONFIG),
           '--allow-candidate-runtime']
    if plan:
        cmd.append('--dry-run')
    env = os.environ.copy()
    for k in ('P800_ALLOW_FOREIGN_HANDLES', 'XPU_EVENT_KL3_ENABLE', 'XPU_VISIBLE_DEVICES', 'PYTHONPATH'):
        env.pop(k, None)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    start = time.monotonic()
    stem = name + ('-plan' if plan else '')
    print(f'[p800] {stem}', flush=True)
    log = ctx.work / f'{stem}.log'
    command_path = ctx.work / f'{stem}-command.json'
    write(command_path, dict(argv=cmd, status='started'))
    contention = None
    if plan:
        result = subprocess.run(cmd, cwd=repo, env=env, text=True, capture_output=True, timeout=120)
        log.write_text(result.stdout + '\n' + result.stderr)
        rc = result.returncode
    else:
        from bench_scratch import execute
        rc, contention = execute(ctx, stem, cmd, env, log)
    write(command_path, dict(argv=cmd, returncode=rc, seconds=time.monotonic() - start))
    if plan:
        require(rc == 0, f'{stem}: {result.stderr[-500:]}')
        return json.loads(result.stdout)
    require(not contention, f'device contention: {stem}, see {stem}-contention.json')
    return rc


def native_summary(root, label):
    path = root / 'summary.json'
    require(path.is_file(), f'{label}: native summary absent, see {label}.log')
    summary = read(path)
    for key in ('error', 'postflight_error'):
        value = summary.get(key, '')
        if re.search(r'selected (physical )?device( [0-9]+)? is occupied', value):
            raise RuntimeError(f'device contention: {label}: {value}, see {path}')
    return summary


def released(root, summary):
    return (summary.get('cleanup_status') == 'passed' and summary.get('postflight_status') == 'passed'
            and summary.get('lease_released') is True and read(root / 'cleanup.json').get('container_absent') is True)


def files(root, *paths):
    return [str(p.relative_to(root)) for p in paths if p.is_file() and p.stat().st_size]
