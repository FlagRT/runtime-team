"""Verify B2 Ascend Vendor Toolkit collected evidence and build machine-readable metrics."""
from __future__ import annotations

import json
from pathlib import Path
import sys

COMPUTE_CASES = ('computation-BF16', 'computation-FP16', 'computation-FP32', 'computation-INT8')
MEM_TRANSFER_CASES = (
    'main_memory-bandwidth',
    'main_memory-capacity',
    'interconnect-h2d',
    'interconnect-d2h',
    'interconnect-h2d-latency',
    'interconnect-d2h-latency',
)
INTERCONNECT_CASES = (
    'interconnect-P2P_intraserver',
    'interconnect-P2P_intraserver-latency',
    'interconnect-MPI_intraserver',
)
ALL_CASES = COMPUTE_CASES + MEM_TRANSFER_CASES + INTERCONNECT_CASES


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def summarize_case(case: str, rec: dict) -> dict:
    metrics = rec.get('metrics') or []
    values = [float(m['value']) for m in metrics if isinstance(m.get('value'), (int, float))]
    units = sorted({str(m.get('unit')) for m in metrics if m.get('unit')})
    out = {
        'status': rec.get('status'),
        'measurement_status': rec.get('measurement_status'),
        'monitoring_status': rec.get('monitoring_status', 'not-run'),
        'diagnosis': rec.get('diagnosis'),
        'diagnosis_status': rec.get('diagnosis_status'),
        'metric_count': len(metrics),
        'units': units,
        'duration_s': rec.get('duration_s'),
        'error': rec.get('error'),
    }
    if values:
        out['min'] = min(values)
        out['max'] = max(values)
    if case == 'interconnect-P2P_intraserver':
        uni = [float(m['value']) for m in metrics if m.get('direction') == 'unidirectional']
        bi = [float(m['value']) for m in metrics if m.get('direction') == 'bidirectional']
        out['unidirectional_range'] = [min(uni), max(uni)] if uni else []
        out['bidirectional_range'] = [min(bi), max(bi)] if bi else []
    if case == 'interconnect-MPI_intraserver':
        verified = sum(1 for m in metrics if m.get('verification_passed') is True)
        out['verified_sizes'] = f'{verified}/{len(metrics)}'
    return out


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    result_dir = work / 'toolkit-run'
    summary = read_json(result_dir / 'summary.json')
    manifest = read_json(result_dir / 'toolkit-evidence/manifest.json')
    dry_run = read_json(work / 'dry-run.json')

    if dry_run.get('kind') != 'toolkit':
        raise AssertionError(f'unexpected dry-run kind: {dry_run.get("kind")}')
    if manifest.get('schema_version') != 3:
        raise AssertionError(f'unexpected manifest schema_version: {manifest.get("schema_version")}')
    for phase in ('pre', 'post'):
        h = manifest.get('health', {}).get(phase, {})
        if h.get('passed') is not True:
            raise AssertionError(f'health {phase} did not pass: {h}')
    if not manifest.get('topology', {}).get('device_map'):
        raise AssertionError('missing topology device_map')

    cases = manifest.get('cases', {})
    missing = [c for c in ALL_CASES if c not in cases]
    if missing:
        raise AssertionError(f'missing toolkit cases: {missing}')

    summarized = {}
    for case in ALL_CASES:
        rec = cases[case]
        if rec.get('measurement_status') != 'passed':
            raise AssertionError(f'{case}: measurement_status != passed: {rec.get("measurement_status")} ({rec.get("error")})')
        if not rec.get('metrics'):
            raise AssertionError(f'{case}: empty metrics')
        if rec.get('diagnosis_status') not in ('passed', 'unsupported', 'not-run'):
            raise AssertionError(f'{case}: unexpected diagnosis_status={rec.get("diagnosis_status")}')
        summarized[case] = summarize_case(case, rec)

    mpi_metrics = cases['interconnect-MPI_intraserver']['metrics']
    if len(mpi_metrics) < 14 or not all(m.get('verification_passed') is True for m in mpi_metrics):
        raise AssertionError(f'HCCL AllReduce verification incomplete: {len(mpi_metrics)}')

    report_gen = summary.get('report_generation', {})
    if report_gen.get('status') != 'passed':
        raise AssertionError(f'toolkit report_generation failed: {report_gen}')
    report_md = result_dir / 'report.md'
    if not report_md.is_file() or report_md.stat().st_size == 0:
        raise AssertionError('missing or empty toolkit report.md')

    out = {
        'toolbox_version': summary.get('toolbox_version'),
        'execution_context': manifest['health']['pre'].get('execution_context'),
        'selected_device_ids': manifest['selection']['selected_device_ids'],
        'manifest_status': manifest.get('status'),
        'health': {
            'pre': manifest['health']['pre']['result'],
            'post': manifest['health']['post']['result'],
        },
        'diagnostics': {k: v.get('status') for k, v in manifest.get('diagnostics', {}).items()},
        'cases': summarized,
        'report_generation': report_gen,
    }
    (work / 'metrics.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Verified {len(summarized)}/13 Ascend Toolkit cases (all measurement_status=passed, pre/post health passed).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
