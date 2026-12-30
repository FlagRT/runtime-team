"""Detect sustained foreign device processes without changing another tenant's state."""
import json
import os
import re
import signal
import subprocess
import threading
import time


def device_pids(output):
    marker = re.search(r'^    Processes(?:\s*:\s*(None))?\s*$', output, re.M)
    if not marker:
        raise ValueError('missing processes section')
    if marker[1]:
        return set()
    pids = {int(p) for p in re.findall(r'^        Process ID\s*:\s*(\d+)\s*$', output, re.M)}
    if not pids:
        raise ValueError('unrecognized xpu-smi process table')
    return pids


def foreign_pids(container, observed):
    if not observed:
        return set()
    rows = subprocess.check_output(['docker', 'top', container, '-eo', 'pid'],
                                   text=True, timeout=10).splitlines()
    owned = {int(pid) for pid in rows if pid.strip().isdigit()}
    if not owned:
        raise ValueError('container process list empty')
    return {pid for pid in observed - owned if os.path.exists(f'/proc/{pid}')}


class ResourceWatch:
    """Only interrupt the owning run. Never send a signal to inspected PIDs."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.observe, daemon=True)
        self.failure = None

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(timeout=35)
        if self.failure:
            raise RuntimeError(self.failure)

    def observe(self):
        previous = set()
        failures = 0
        with (self.ctx.work / 'occupancy.jsonl').open('w') as stream:
            while not self.stop.wait(4):
                record = {'at': time.time()}
                try:
                    pids = set()
                    for card in self.ctx.cards:
                        text = subprocess.check_output(['xpu-smi', '-i', str(card), '-q'],
                                                       text=True, timeout=10)
                        pids.update(device_pids(text))
                    foreign = foreign_pids(self.ctx.container, pids)
                    record.update(processes=len(pids), foreign=len(foreign))
                    if previous & foreign:
                        self.failure = 'device contention observed in successive samples'
                    previous = foreign
                    failures = 0
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    record['failure'] = str(exc)
                    failures += 1
                    if failures >= 3:
                        self.failure = 'device observation unavailable'
                stream.write(json.dumps(record) + '\n')
                stream.flush()
                if self.failure and not self.stop.is_set():
                    os.kill(os.getpid(), signal.SIGTERM)
                    return
