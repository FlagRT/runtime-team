"""Optional B1/B2 native result staging. All CLI logs stay on the shared volume."""
import os
from pathlib import Path
import shutil
import stat
import tempfile

from bench import digest, private_results, read, require, write
from bench_watch import watch

VARIABLE = 'FLAGPERF_RESULTS_SCRATCH'
LOCAL_ROOT = Path('/data1')


class TransferError(RuntimeError):
    """The result tree could not be verified or its private copy safely released."""


def scratch_root():
    value = os.environ.get(VARIABLE)
    if value is None:
        return None
    path = Path(value)
    require(path.is_absolute() and path.resolve(strict=True) == path and LOCAL_ROOT in path.parents,
            f'{VARIABLE} must designate a private directory below {LOCAL_ROOT}')
    info = path.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
            f'{VARIABLE} must be owned by the current user with mode 0700')
    return path


def copy_files(source, target):
    """Create private copies without propagating local filesystem ACLs to Lustre."""
    for item in source.iterdir():
        dest = target / item.name
        mode = item.lstat().st_mode
        if stat.S_ISDIR(mode):
            dest.mkdir(mode=0o700)
            copy_files(item, dest)
        else:
            require(stat.S_ISREG(mode), f'Unexpected file type in native results: {item}')
            fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode & 0o700)
            with os.fdopen(fd, 'wb') as out, item.open('rb') as inp:
                shutil.copyfileobj(inp, out, 1024 * 1024)


def manifest(root):
    result = {}

    def visit(directory):
        for item in sorted(directory.iterdir()):
            info = item.lstat()
            if stat.S_ISDIR(info.st_mode):
                visit(item)
            else:
                require(stat.S_ISREG(info.st_mode), f'Unexpected file type in native results: {item}')
                result[item.relative_to(root).as_posix()] = dict(bytes=info.st_size, sha256=digest(item))

    visit(root)
    return result


def restore(source, dest, receipt, record):
    require(source.is_dir() and not source.is_symlink(), f'Native results missing: {source}')
    partial = Path(tempfile.mkdtemp(prefix=f'.{dest.name}-', dir=dest.parent))
    record['staging'] = str(partial)
    copy_files(source, partial)
    expected = manifest(source)
    observed = manifest(partial)
    require(expected.keys() == observed.keys(), 'Different native and shared file lists')
    for name, info in expected.items():
        require(observed[name] == info, f'Native result checksum mismatch: {name}')
    require(not os.path.lexists(dest), f'Shared result already exists: {dest}')
    partial.rename(dest)
    record.pop('staging')
    record.update(status='verified', files=observed, count=len(observed),
                  bytes=sum(f['bytes'] for f in observed.values()))
    write(receipt, record)
    # A copied snapshot alone cannot prove that a native container has stopped.
    for marker in source.glob('*/container-create.json') if record['toolkit'] else source.glob('container-create.json'):
        cleanup = marker.parent / 'cleanup.json'
        require(cleanup.is_file() and read(cleanup).get('container_absent') is True,
                'Unconfirmed native cleanup, retaining scratch results')


def execute(ctx, name, cmd, env, log):
    scratch = scratch_root()
    if scratch is None:
        return watch(ctx, name, cmd, env, log)
    toolkit = cmd[3] == 'toolkit'
    arg = cmd.index('--result-root' if toolkit else '--result-dir') + 1
    dest = ctx.work / 'results' / name
    require(Path(cmd[arg]) == dest and not os.path.lexists(dest), f'Invalid native result destination: {dest}')
    local = Path(tempfile.mkdtemp(prefix='flagperf-' + name + '-', dir=scratch))
    source = local / 'results' / name
    receipt = ctx.work / f'{name}-results-transfer.json'
    record = dict(source=str(source), destination=str(dest.relative_to(ctx.work)), toolkit=toolkit,
                  status='started', scratch_removed=False)
    write(receipt, record)
    private_results(source.parent)
    cmd[arg] = str(source)
    # The watcher and original command record must agree with the actual bind mount.
    write(ctx.work / f'{name}-command.json', dict(argv=cmd, status='started'))
    try:
        rc, note = watch(ctx, name, cmd, env, log)
        record['returncode'] = rc
        return rc, note
    finally:
        try:
            restore(source, dest, receipt, record)
            shutil.rmtree(source)
            source.parent.rmdir()
            local.rmdir()
            record['scratch_removed'] = True
            write(receipt, record)
        except Exception as exc:
            record.update(status='failed', error=str(exc))
            write(receipt, record)
            raise TransferError(f'{name}: {exc}, see {receipt.name}') from exc


def result_artifacts(work, artifacts):
    return artifacts + sorted(p.name for p in work.glob('*-results-transfer.json'))
