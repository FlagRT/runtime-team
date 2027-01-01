"""Verify B1 Base Benchmark collected artifacts and build machine-readable metrics."""
from __future__ import annotations

import json
from pathlib import Path
import sys


EXPECTED_SUPPORTED = (
    'computation-FP16',
    'computation-BF16',
    'computation-FP32',
    'computation-INT8',
    'main_memory-bandwidth',
    'interconnect-h2d',
    'interconnect-d2h',
    'main_memory-capacity',
    'interconnect-MPI_intraserver',
    'interconnect-P2P_intraserver',
)
EXPECTED_UNSUPPORTED = (
    'computation-FP64',
    'computation-FP8',
    'computation-TF32',
    'interconnect-MPI_interserver',
    'interconnect-P2P_interserver',
)
COMPUTE_CASES = ('computation-FP16', 'computation-BF16', 'computation-FP32', 'computation-INT8')
TRANSFER_CASES = ('main_memory-bandwidth', 'interconnect-h2d', 'interconnect-d2h')
CAPACITY_CASES = ('main_memory-capacity',)
COMM_CASES = ('interconnect-MPI_intraserver', 'interconnect-P2P_intraserver')


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def verify_case_run(runs_dir: Path, case: str, *, allow_flagcx_teardown_sigabrt: bool = False) -> dict:
    case_dir = runs_dir / case
    summary = read_json(case_dir / 'summary.json')
    result = read_json(case_dir / 'benchmark-result.json')
    report_md = case_dir / 'report.md'
    if not report_md.is_file() or report_md.stat().st_size == 0:
        raise AssertionError(f'{case}: missing or empty report.md')
    if summary.get('report_generation', {}).get('status') != 'passed':
        raise AssertionError(f'{case}: report_generation failed: {summary.get("report_generation")}')
    if summary.get('host_postflight', {}).get('status') != 'passed':
        raise AssertionError(f'{case}: host_postflight failed: {summary.get("host_postflight")}')
    if result.get('fallback_count', -1) != 0:
        raise AssertionError(f'{case}: unexpected cpu fallback: {result.get("fallback_count")}')
    if result.get('status') != 'passed':
        raise AssertionError(f'{case}: measurement_status != passed: {result.get("status")}')
    metrics = result.get('metrics') or []
    if not metrics or any(not isinstance(m.get('value'), (int, float)) or m['value'] <= 0 for m in metrics):
        raise AssertionError(f'{case}: invalid or non-positive metrics: {metrics}')

    bench_log_rel = result.get('benchmark_log')
    bench_log_text = (case_dir / bench_log_rel).read_text(encoding='utf-8', errors='replace') if bench_log_rel else ''
    teardown_diag = None
    exec_status = summary.get('execution_status')
    rc = summary.get('container_returncode')
    if exec_status != 'passed':
        if not allow_flagcx_teardown_sigabrt:
            raise AssertionError(f'{case}: execution_status={exec_status}, rc={rc}')
        has_free_err = 'free(): invalid pointer' in bench_log_text
        has_sigabrt = 'Signal 6 (SIGABRT)' in bench_log_text or 'exitcode: -6' in bench_log_text
        if not (has_free_err and has_sigabrt):
            raise AssertionError(f'{case}: unexpected non-teardown failure (rc={rc})')
        teardown_diag = 'flagcx_62fe6153_bline_stream_destroy_sigabrt'

    if case == 'interconnect-MPI_intraserver':
        for r in (0, 1):
            marker = f'Rank {r}: AllReduce SUM correctness passed; expected=3'
            if marker not in bench_log_text:
                raise AssertionError(f'{case}: missing correctness marker {marker!r}')
    if case == 'main_memory-capacity':
        gib_vals = [m['value'] for m in metrics if m.get('unit') == 'GiB']
        if not gib_vals or max(gib_vals) < 50.0:
            raise AssertionError(f'{case}: allocated HBM GiB too low: {gib_vals}')

    mon = summary.get('monitoring', {})
    mon_status = summary.get('monitoring_status')
    if mon_status not in ('passed', 'partial'):
        raise AssertionError(f'{case}: unexpected monitoring_status={mon_status}')
    svg_rel = summary.get('report_generation', {}).get('monitor_svg')
    if svg_rel and not (case_dir / svg_rel).is_file():
        raise AssertionError(f'{case}: declared monitor_svg missing: {svg_rel}')

    return {
        'case': case,
        'flagperf_status': summary.get('status'),
        'execution_status': exec_status,
        'measurement_status': summary.get('measurement_status'),
        'monitoring_status': mon_status,
        'container_returncode': rc,
        'fallback_count': result.get('fallback_count'),
        'expected_ranks': result.get('expected_ranks'),
        'observed_ranks': result.get('observed_ranks'),
        'metrics': [{'rank': m['rank'], 'metric': m['metric'], 'value': m['value'], 'unit': m['unit']} for m in metrics],
        'wall_clock_duration_s': summary.get('wall_clock_duration_s'),
        'monitor_samples': mon.get('in_window_sample_counts') or mon.get('sample_counts'),
        'report_md': str(report_md.relative_to(runs_dir)),
        'teardown_diagnosis': teardown_diag,
    }


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    dry_runs = read_json(work / 'dry-runs.json')
    for case in EXPECTED_SUPPORTED:
        rec = dry_runs.get(case)
        if not rec or rec.get('applicability', {}).get('status') != 'applicable':
            raise AssertionError(f'dry-run {case} expected applicable, got {rec}')
    for case in EXPECTED_UNSUPPORTED:
        rec = dry_runs.get(case)
        app = (rec or {}).get('applicability', {})
        if app.get('status') != 'skipped' or not app.get('reason'):
            raise AssertionError(f'dry-run {case} expected skipped with reason, got {rec}')

    device_env = read_json(work / 'device.json')
    runs_dir = work / 'runs'
    out = {
        'dry_run_applicable': list(EXPECTED_SUPPORTED),
        'dry_run_skipped': {c: dry_runs[c]['applicability']['reason'] for c in EXPECTED_UNSUPPORTED},
        'device': device_env,
        'cases': {},
    }
    for case in COMPUTE_CASES:
        out['cases'][case] = verify_case_run(runs_dir, case)
    for case in TRANSFER_CASES:
        out['cases'][case] = verify_case_run(runs_dir, case)
    for case in CAPACITY_CASES:
        out['cases'][case] = verify_case_run(runs_dir, case)
    for case in COMM_CASES:
        out['cases'][case] = verify_case_run(runs_dir, case, allow_flagcx_teardown_sigabrt=True)

    (work / 'metrics.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Verified {len(out["cases"])} executed Base cases + {len(EXPECTED_UNSUPPORTED)} skipped dry-run cases.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
