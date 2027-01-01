"""The O1 environment verdict covers every launched worker, including failures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from case import TEAM, compat_workers, digest, write


class WorkerEvidence(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.gpu = self.root / 'workers/device'
        self.cpu = self.root / 'workers/reference'
        for worker in (self.cpu, self.gpu):
            worker.mkdir(parents=True)
            write(worker / 'command.json', {'argv': []})
            write(worker / 'bootstrap.json', dict(cpu_isolated=worker == self.cpu,
                  site_hooks_executed=worker == self.gpu, environment={'PYTHONPATH': TEAM + '/compat/legacy_sdnn'}))
            (worker / 'server.log').write_text('[gemm_compat] enabled:' if worker == self.gpu else '')
        self.seal()

    def seal(self):
        write(self.root / 'artifacts.json', dict(files={
            str(p.relative_to(self.root)): digest(p) for p in self.root.glob('workers/*/*')}))

    def test_all_workers_covered(self):
        self.assertTrue(compat_workers(self.root))
        missing = self.root / 'workers/incomplete'
        missing.mkdir()
        write(missing / 'command.json', {})
        self.seal()
        self.assertFalse(compat_workers(self.root))

    def test_failed_worker(self):
        write(self.gpu / 'bootstrap-error.json', {'type': 'RuntimeError'})
        self.seal()
        self.assertFalse(compat_workers(self.root))

    def test_changed_log_and_failed_hook(self):
        (self.gpu / 'server.log').write_text('[gemm_compat] enabled: different')
        self.assertFalse(compat_workers(self.root))
        (self.gpu / 'server.log').write_text('[gemm-compat/sitecustomize] error')
        self.seal()
        self.assertFalse(compat_workers(self.root))
