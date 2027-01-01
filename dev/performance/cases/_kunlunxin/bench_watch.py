"""Observe P800 owners during native B1/B2 commands. Signal only our child CLI."""
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess

from bench import IMAGE_ID, output, read, require, uuid, write


def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def processes(raw, expected):
    ids = re.findall(r'^\s*XPU UUID\s*:\s*(\S+)\s*$', raw, re.M)
    require(len(ids) == 1 and uuid(ids[0]) == uuid(expected), 'unconfirmed card UUID')
    rows = re.findall(r'^ +Process ID[ \t]*:[ \t]*(\d+)[ \t]*$', raw, re.M)
    if not rows:
        require(re.search(r'^ +Processes[ \t]*:[ \t]*None[ \t]*$', raw, re.M), 'ambiguous process table')
    return {int(pid) for pid in rows if int(pid) > 0}


def ours(record, root, summary, toolkit):
    suffix = '/toolkit-evidence' if toolkit else ''
    dest = '/workspace/FlagPerf/results' + suffix
    expected = root / ('toolkit-evidence' if toolkit else 'artifacts')
    labels = record.get('Config', {}).get('Labels', {})
    return (summary['status'] == 'running' and record['Image'] == IMAGE_ID and summary['run_id']
            and labels.get('flagperf.run_id') == summary['run_id']
            and any(m['Type'] == 'bind' and m['RW'] and m['Destination'] == dest
                    and Path(m['Source']).resolve() == expected.resolve() for m in record['Mounts']))


def top(cid):
    rows = output('docker', 'top', cid, '-eo', 'pid', timeout=5).splitlines()
    require(len(rows) > 1 and rows[0].strip() == 'PID'
            and all(line.strip().isdigit() for line in rows[1:]), 'invalid docker top')
    return set(map(int, rows[1:]))


def observe(root, toolkit, cards):
    if not (root / 'container-start.json').is_file() or (root / 'cleanup.json').exists():
        return None
    summary = read(root / 'summary.json')
    cid = read(root / 'container-inspect.json')['Id']
    require(re.fullmatch(r'[0-9a-f]{64}', cid), 'invalid Docker ID')
    record, = json.loads(output('docker', 'inspect', cid, timeout=5))
    if not record['State']['Running']:
        return None
    require(record['Id'] == cid and ours(record, root, summary, toolkit), 'unconfirmed container ownership')
    # Short-lived native Toolkit subprocesses can start/exit during the SMI sample.
    # Exclude both snapshots and PIDs that have disappeared. A transient sample
    # alone never triggers termination.
    known = top(cid)
    device = {card: processes(output('xpu-smi', '-i', str(card), '-q', timeout=5), uid)
              for card, uid in cards.items()}
    known |= top(cid)
    unknown = {(card, pid) for card, pids in device.items() for pid in pids - known
               if Path('/proc', str(pid)).is_dir()}
    return dict(at=stamp(), container=cid, run_id=summary['run_id'], own_pids=sorted(known),
                devices={k: sorted(v) for k, v in device.items()}, others=sorted(unknown))


def consecutive(previous, sample):
    observed = {} if sample is None else {pair: previous.get(pair, 0) + 1 for pair in sample['others']}
    return observed, sorted(pair for pair, count in observed.items() if count >= 3)


def watch(ctx, stem, cmd, env, log):
    toolkit = cmd[3] == 'toolkit'
    argument = '--result-root' if toolkit else '--result-dir'
    folder = Path(cmd[cmd.index(argument) + 1])
    selected = map(int, cmd[cmd.index('--physical-device-ids') + 1].split(','))
    cards = {card: ctx.uuids[ctx.cards.index(card)] for card in selected}
    counts = {}
    note = None
    with log.open('w') as stream, (ctx.work / (stem + '-owners.jsonl')).open('w') as observations:
        runner = subprocess.Popen(cmd, cwd=ctx.work / 'FlagPerf', env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            while runner.poll() is None:
                try:
                    runner.wait(timeout=5)
                    break
                except subprocess.TimeoutExpired:
                    pass
                matches = list(folder.glob('*/summary.json')) if toolkit else [folder / 'summary.json']
                if len(matches) != 1:
                    counts = {}
                    continue
                root = matches[0].parent
                try:
                    sample = observe(root, toolkit, cards)
                except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
                    print(json.dumps(dict(at=stamp(), query_error=str(exc))), file=observations, flush=True)
                    sample = None
                counts, confirmed = consecutive(counts, sample)
                if sample:
                    print(json.dumps(sample), file=observations, flush=True)
                if confirmed and runner.poll() is None and not (root / 'cleanup.json').exists():
                    note = dict(at=stamp(), cli=runner.pid, sample=sample, confirmed=confirmed,
                                action='SIGTERM to the native CLI')
                    write(ctx.work / (stem + '-contention.json'), note)
                    # The native CLI's SIGTERM handler runs its own finally block,
                    # stops its sampler and container, and releases the device lease.
                    runner.terminate()
                    runner.wait()
                    break
        except BaseException:
            if runner.poll() is None:
                runner.terminate()
                runner.wait()
            raise
    if note:
        note.update(returncode=runner.returncode, finished=stamp())
        if (root / 'cleanup.json').is_file():
            note['container_absent'] = read(root / 'cleanup.json').get('container_absent')
        note['lease_released'] = read(root / 'summary.json').get('lease_released')
        write(ctx.work / (stem + '-contention.json'), note)
    return runner.returncode, note
