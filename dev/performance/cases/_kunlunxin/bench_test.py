"""Offline regression checks. Never invoke Docker, SMI, or the device executor."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import bench
from bench_reports import attachments, inventory
import bench_scratch as scratch
import bench_watch as watch

CASES = Path(__file__).resolve().parent.parent
FP = CASES.parents[2] / 'FlagPerf'
UUID = '00000000-0000-0000-0000-000000000001'


def load(name):
    return SimpleNamespace(**runpy.run_path(str(CASES / (name + '-kunlunxin') / 'scripts/case.py')))


b1, b2, o1 = map(load, ['base-benchmark', 'toolkit', 'operation'])


class EvidenceTests(unittest.TestCase):
    def test_declarations_are_candidate(self):
        paths = (bench.CONFIG, bench.PROFILE, bench.VENDOR / 'image-manifest.json', bench.VENDOR / 'stack.lock.yaml')
        manifest = bench.read(FP / bench.VENDOR / 'image-manifest.json')
        stack = bench.read(FP / bench.VENDOR / 'stack.lock.yaml')
        image = {k: manifest[k] for k in ('image', 'image_id', 'repo_digests', 'created')}
        digests = bench.verify_declarations(FP, image, stack['host_observed'], '4.2.1rc0', True)
        self.assertEqual(set(digests), set(map(str, paths)))
        self.assertFalse(manifest['validated'])
        self.assertEqual(manifest['release_stage'], 'candidate')
        self.assertFalse(stack['validated'])
        self.assertEqual(stack['release_stage'], 'candidate')
        with self.assertRaises(RuntimeError):
            bench.verify_declarations(FP, dict(image, image_id='sha256:' + '0' * 64), stack['host_observed'], '4.2.1rc0', True)

    def test_b1_rank_and_numeric_validation(self):
        metrics = [dict(status='passed', rank=i, elapsed_seconds=1, unit='GB/s', metric='bw', value=1)
                   for i in range(2)]
        result = dict(metrics=metrics, observed_ranks=[0, 1], missing_ranks=[], status='passed')
        self.assertTrue(b1.metric_gate(result, 2))
        metrics[-1]['value'] = float('nan')
        self.assertFalse(b1.metric_gate(result, 2))
        metrics.pop()
        self.assertFalse(b1.metric_gate(result, 2))

    def test_b2_timing_and_monitor_gates(self):
        settings = dict(minimum_seconds=15, samples=50)
        target = dict(measurement_status='passed', diagnosis_status='passed', commands=[dict(returncode=0)],
                      point=dict(mode='d2d'), metrics=[dict(value=1, correctness=True, checked_values=1, sample_count=50)],
                      measurement_window=dict(role='measurement', started_monotonic_s=7, finished_monotonic_s=22),
                      monitoring_status='passed', monitor_sample_counts={'2': 10}, invalid_monitor_samples=0,
                      bindings=[dict(host_physical_id=2)])
        self.assertTrue(b2.target_ok(target, settings))
        self.assertTrue(b2.monitored(target))
        target['measurement_window']['finished_monotonic_s'] -= 1
        target['monitor_sample_counts']['2'] -= 1
        self.assertFalse(b2.target_ok(target, settings))
        self.assertFalse(b2.monitored(target))
        target.update(point=dict(mode='capacity-query'), measurement_window=dict(role='capacity-query'),
                      monitor_scope='static', metrics=[dict(field=f'Memory Usage/{k}_memory_mib',
                      value=v, unit='MiB', source_kind='xpu-smi') for k, v in [('total', 2), ('used', 0), ('free', 2)]])
        self.assertTrue(b2.target_ok(target, settings))
        self.assertTrue(b2.monitored(target))

    def test_o1_fallback_and_timeline(self):
        row = dict.fromkeys(('status','correctness','measurement_correctness','routing','phase_consistency'), 'passed')
        row.update(memory='measured', fallback=False, median_us=1, uuid=UUID, profiling='measured',
                   kernels=5, device_union_us=[1] * 5)
        self.assertTrue(o1.trusted(row, UUID))
        self.assertTrue(o1.timeline_ok(row))
        row.update(fallback=True, device_union_us=[1] * 4)
        self.assertFalse(o1.trusted(row, UUID))
        self.assertFalse(o1.timeline_ok(row))

    def test_o1_dry_plans(self):
        cli = [sys.executable, '-B', '-S', str(FP / 'operation/run.py')]
        catalog = {it['case']: it['dtypes'] for it in json.loads(subprocess.check_output(cli + ['list']))}
        self.assertEqual(len(catalog), 52)
        for label, (dtype, cases) in {**o1.REPS, 'full-matrix': (None, [])}.items():
            types = [dtype] if dtype else o1.DTYPES
            args = o1.arguments(label, types, cases)
            plan = json.loads(subprocess.check_output(cli + args + ['--dry-run']))
            self.assertTrue(o1.validate_plan(plan, catalog, types, cases))
            if label == 'full-matrix':
                self.assertEqual(sum(t['applicable'] for t in plan['tasks']), 308)
                self.assertEqual(len(plan['tasks']), 728)


class ResultTransferTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.work = root / 'shared'
        (self.work / 'results').mkdir(mode=0o700, parents=True)
        self.local = root / 'local'
        self.local.mkdir(mode=0o700)
        self.ctx = SimpleNamespace(work=self.work)
        # This test runs in one UID namespace. The real host separately checks
        # ACL inheritance by UID 0 and the invoking UID before starting Docker.
        for p in [patch.dict(os.environ, {scratch.VARIABLE: str(self.local)}),
                  patch.object(scratch, 'LOCAL_ROOT', root),
                  patch.object(scratch, 'private_results', lambda path: path.mkdir(mode=0o700))]:
            p.start()
            self.addCleanup(p.stop)

    def invoke(self, label, runner, toolkit=False):
        flag = '--result-root' if toolkit else '--result-dir'
        args = ['toolkit' if toolkit else 'benchmark', 'run', flag, self.work / 'results' / label]
        with patch.object(scratch, 'watch', side_effect=runner):
            return bench.base(self.ctx, label, args)

    def produce(self, ctx, name, cmd, env, log):
        toolkit = cmd[3] == 'toolkit'
        where = Path(cmd[cmd.index('--result-root' if toolkit else '--result-dir') + 1])
        self.assertIn(self.local, where.parents)
        self.assertEqual(log.parent, self.work)
        root = where / 'run-id' if toolkit else where
        root.mkdir(parents=True)
        (root / 'empty.log').touch()
        (root / 'result.json').write_text('test')
        return int(toolkit), None

    def test_successful_and_failed_commands(self):
        for toolkit in (False, True):
            label = 'full' if toolkit else 'computation-FP32'
            self.assertEqual(self.invoke(label, self.produce, toolkit), int(toolkit))
            receipt = bench.read(self.work / f'{label}-results-transfer.json')
            self.assertEqual(receipt['status'], 'verified')
            self.assertEqual(receipt['count'], 2)
            self.assertTrue(receipt['scratch_removed'])
            self.assertEqual(receipt['files'], scratch.manifest(self.work / 'results' / label))
            self.assertEqual(list(self.local.iterdir()), [])
        self.assertEqual(len(scratch.result_artifacts(self.work, [])), 2)

    def test_interruption_preserves_exception_after_transfer(self):
        def interrupted(*args):
            self.produce(*args)
            raise InterruptedError('fixture')
        with self.assertRaises(InterruptedError):
            self.invoke('smoke', interrupted)
        self.assertEqual((self.work / 'results/smoke/result.json').read_text(), 'test')
        self.assertFalse(list(self.local.iterdir()))

    def test_checksum_mismatch_retains_original(self):
        with patch.object(shutil, 'copyfileobj', side_effect=lambda src, dst, n: dst.write(b'corrupt')):
            with self.assertRaises(scratch.TransferError):
                self.invoke('broken', self.produce)
        receipt = bench.read(self.work / 'broken-results-transfer.json')
        self.assertEqual(receipt['status'], 'failed')
        self.assertFalse(receipt['scratch_removed'])
        self.assertEqual((Path(receipt['source']) / 'result.json').read_text(), 'test')
        self.assertFalse((self.work / 'results/broken').exists())

    def test_private_root_required_and_default_path_unchanged(self):
        self.local.chmod(0o755)
        with self.assertRaises(RuntimeError):
            scratch.scratch_root()
        del os.environ[scratch.VARIABLE]
        self.assertIsNone(scratch.scratch_root())
        with patch.object(scratch, 'watch', return_value=(0, None)) as child:
            self.assertEqual(bench.base(self.ctx, 'dry', ['benchmark', 'run']), 0)
            self.assertNotIn(str(self.local), child.call_args.args[2])
        self.assertEqual(scratch.result_artifacts(self.work, []), [])


class ReportTests(unittest.TestCase):
    def test_toolkit_native_report_charts_and_local_sources(self):
        with patch.object(sys, 'path', [str(FP / 'base'), *sys.path]):
            from toolkits._common.kunlunxin.P800.report import generate_and_record
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            root = work / 'results/full/unique-id'
            evidence = root / 'toolkit-evidence'
            case = 'main_memory-bandwidth'
            target = evidence / 'cases' / case / 'sample'
            target.mkdir(parents=True)
            source = target / 'microbenchmark.stdout'
            source.write_text('synthetic fixture')
            point = dict(mode='d2d', source=2, bytes=1024)
            metric = dict(point=point, value=10.0, field='P800_METRIC/samples_ns', unit='GB/s',
                          source=str(source.relative_to(evidence)))
            bench.write(target / 'samples.json', dict(samples_ns=[5, 6, 7]))
            data = dict(metrics=[metric], targets=[dict(target='sample', point=point)])
            bench.write(target.parent / 'metrics.json', data)
            bench.write(evidence / 'manifest.json', dict(schema_version=1, cases={case: data}))
            bench.write(root / 'summary.json', dict(suite='kunlunxin-p800-toolkit'))
            for path in ('image-identity.json', 'code-identity.json', 'toolkit-evidence/provenance.json',
                         'toolkit-evidence/diagnostics/coverage.json', 'toolkit-evidence/monitor/samples.raw.jsonl'):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                bench.write(root / path, {})
            sample = dict(physical_id=2, valid=True, values=dict(power_w=42), started_offset_s=0, finished_offset_s=1)
            (evidence / 'monitor/samples.jsonl').write_text((json.dumps(sample) + '\n') * 25)
            report = generate_and_record(root)
            reports = [root / 'report.md', root / 'report_monitor.md']
            paths, issues = attachments(work, root, reports, toolkit=report)
            self.assertEqual(issues, [])
            self.assertEqual(sum(p.endswith('.svg') for p in paths), 10)
            self.assertIn(str(source.relative_to(work)), paths)
            self.assertIn(str((target / 'samples.json').relative_to(work)), paths)
            self.assertIn(str((evidence / 'monitor/samples.jsonl').relative_to(work)), paths)
            svg = root / report['assets'][0]['path']
            svg.write_text('damaged')
            paths, issues = attachments(work, root, reports, toolkit=report)
            self.assertTrue(any('hash mismatch' in msg for msg in issues))
            self.assertNotIn(str(svg.relative_to(work)), paths)

    def test_operation_sealed_synthetic_inputs_and_missing_results(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            report = work / 'report.md'
            report.write_text('[inputs](inputs.pt) [task](unit%20test.json) [missing](missing.json)')
            paths = ['inputs.pt', 'unit test.json']
            for name in paths:
                (work / name).write_text('synthetic fixture')
            seal = {name: bench.digest(work / name) for name in paths}
            found, issues = attachments(work, work, [report], sealed=seal)
            self.assertEqual(issues, ['missing missing.json'])
            self.assertEqual(set(found), {'report.md', *paths})
            (work / 'inputs.pt').write_text('modified')
            found, issues = attachments(work, work, [report], sealed=seal)
            self.assertNotIn('inputs.pt', found)
            self.assertTrue(any('seal mismatch' in msg for msg in issues))

    def test_sensitive_and_external_links_are_excluded(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            root = work / 'run'
            root.mkdir()
            (work / 'outside.json').write_text('{}')
            (root / 'alias.json').symlink_to(work / 'outside.json')
            bench.write(root / 'container-inspect.json', dict(Config=dict(Env=['API_TOKEN=example'])))
            report = root / 'report.md'
            report.write_text('[alias](alias.json) [private](container-inspect.json) [parent](../outside.json)')
            paths, issues = attachments(work, root, [report])
            self.assertEqual(paths, ['run/report.md'])
            self.assertEqual(len(issues), 3)
            self.assertEqual(inventory(work, paths * 2 + ['run/alias.json', str(work / 'outside.json')], []), paths)


class ContentionTests(unittest.TestCase):
    def test_device_and_ownership(self):
        raw = (FP / 'base/tests/fixtures/p800-query.txt').read_text()
        self.assertEqual(watch.processes(raw, UUID), set())
        busy = raw.replace('    Processes                             : None', '    Processes\n        Process ID : 489')
        self.assertEqual(watch.processes(busy, UUID), {489})
        with self.assertRaises(RuntimeError):
            watch.processes(raw, UUID[:-1] + '2')
        root = Path('/tmp/unique-job')
        summary = dict(status='running', run_id='mine')
        record = dict(Image=bench.IMAGE_ID, Config=dict(Labels={'flagperf.run_id': 'mine'}),
                      Mounts=[dict(Type='bind', RW=True, Source=str(root / 'artifacts'),
                                   Destination='/workspace/FlagPerf/results')])
        self.assertTrue(watch.ours(record, root, summary, False))
        self.assertFalse(watch.ours(record, root, summary, True))
        self.assertFalse(watch.ours(record, root.parent, summary, False))
        self.assertFalse(watch.ours(record, root, dict(summary, run_id='other'), False))

    def test_worker_start_and_exit_during_query(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cid = 'a' * 64
            bench.write(root / 'summary.json', dict(status='running', run_id='mine'))
            bench.write(root / 'container-inspect.json', dict(Id=cid))
            (root / 'container-start.json').touch()
            record = dict(Id=cid, Image=bench.IMAGE_ID, State=dict(Running=True),
                          Config=dict(Labels={'flagperf.run_id': 'mine'}),
                          Mounts=[dict(Type='bind', RW=True, Source=str(root / 'toolkit-evidence'),
                                       Destination='/workspace/FlagPerf/results/toolkit-evidence')])
            answers = [json.dumps([record]), 'PID\n 31\n 32',
                       f'    XPU UUID : GPU-{UUID}\n    Processes\n        Process ID : 32\n'
                       '        Process ID : 33\n        Process ID : 99\n', 'PID\n 31\n 33']
            with patch.object(watch, 'output', side_effect=answers), patch.object(Path, 'is_dir', return_value=True):
                row = watch.observe(root, True, {4: UUID})
            self.assertEqual(row['others'], [(4, 99)])

    def test_process_races_and_missing_samples(self):
        observations = [[(1, 9)], [(1, 9)], None, [(1, 9)], [(0, 9)], [(0, 9)], [(0, 9)]]
        counts = {}
        for idx, row in enumerate(observations):
            counts, confirmed = watch.consecutive(counts, None if row is None else dict(others=row))
            self.assertEqual(confirmed, [] if idx < 6 else [(0, 9)])

    def test_soft_signal_only_to_our_runner(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = SimpleNamespace(work=root, cards=[1, 2], uuids=[UUID, UUID[:-1]+'2'])
            runner = Mock(pid=999, returncode=1)
            runner.poll.return_value = None
            runner.wait.side_effect = [subprocess.TimeoutExpired('base', 5)] * 3 + [1]
            def cleanup():
                bench.write(root / 'cleanup.json', dict(container_absent=True))
            runner.terminate.side_effect = cleanup
            bench.write(root / 'summary.json', dict(lease_released=True))
            cmd = ['python', '-B', 'base/run.py', 'benchmark', '--result-dir', str(root),
                   '--physical-device-ids', '1']
            with patch.object(watch.subprocess, 'Popen', return_value=runner), \
                    patch.object(watch, 'observe', return_value=dict(others=[(1, 89)])) as observed:
                rc, note = watch.watch(ctx, 'test', cmd, {}, root / 'test.log')
            observed.assert_called_with(root, False, {1: UUID})
            runner.terminate.assert_called_once_with()
            runner.kill.assert_not_called()
            self.assertEqual(rc, 1)
            self.assertTrue(note['container_absent'] and note['lease_released'])


if __name__ == '__main__':
    unittest.main()
