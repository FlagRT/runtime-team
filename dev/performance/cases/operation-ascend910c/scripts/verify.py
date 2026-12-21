"""Verify O1 Operation acceptance artifacts and build machine-readable metrics."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def find_run_dir(parent: Path, prefix: str = 'operation-') -> Path:
    runs = sorted(p for p in parent.glob(f'{prefix}*') if p.is_dir())
    if len(runs) != 1:
        raise AssertionError(f'expected 1 {prefix}* dir under {parent}, found {runs}')
    return runs[0]


def verify_passed_run(run_dir: Path, expected_count: int, *, require_profiling: bool = False) -> dict:
    summary = read_json(run_dir / 'summary.json')
    manifest = read_json(run_dir / 'artifacts.json')
    report_md = run_dir / 'report.md'
    if not report_md.is_file() or report_md.stat().st_size == 0:
        raise AssertionError(f'{run_dir.name}: missing or empty report.md')
    if not manifest.get('files'):
        raise AssertionError(f'{run_dir.name}: empty sealed manifest')
    if summary.get('status') != 'passed':
        raise AssertionError(f'{run_dir.name}: expected status=passed, got {summary.get("status")} ({summary.get("counts")})')
    tasks = summary.get('tasks') or []
    if len(tasks) != expected_count:
        raise AssertionError(f'{run_dir.name}: expected {expected_count} tasks, got {len(tasks)}')

    rows = []
    for t in tasks:
        if t.get('status') != 'passed':
            raise AssertionError(f'{run_dir.name} {t["case"]}/{t["dtype"]}/{t["oplib"]}: status={t.get("status")}')
        if t.get('correctness', {}).get('status') != 'passed':
            raise AssertionError(f'{t["case"]}: correctness != passed')
        if t.get('routing', {}).get('status') != 'passed':
            raise AssertionError(f'{t["case"]}: routing != passed')
        if t.get('measurement_fallback_observed'):
            raise AssertionError(f'{t["case"]}: unexpected measurement fallback')
        if t.get('memory', {}).get('status') != 'measured':
            raise AssertionError(f'{t["case"]}: memory status={t.get("memory", {}).get("status")}')
        prof = t.get('profiling', {})
        if require_profiling:
            if prof.get('status') != 'measured':
                raise AssertionError(f'{t["case"]}: profiling status={prof.get("status")} ({prof.get("reason")})')
        prof_tl = ((prof.get('groups') or [{}])[0].get('timeline') or {}) if require_profiling and prof.get('groups') else {}
        prof_calls = prof_tl.get('calls') or []
        prof_union_vals = [float(c['device_union_us']) for c in prof_calls if isinstance(c.get('device_union_us'), (int, float))]
        prof_kernel_names = sorted({str(k.get('name')) for k in (prof_tl.get('kernels') or []) if k.get('name')})
        rows.append({
            'case': t['case'],
            'dtype': t['dtype'],
            'oplib': t['oplib'],
            'status': t['status'],
            'routing_status': t['routing']['status'],
            'correctness_status': t['correctness']['status'],
            'median_us': t.get('measurement', {}).get('median_us'),
            'throughput_op_s': t.get('measurement', {}).get('throughput_op_s'),
            'memory_status': t['memory']['status'],
            'peak_memory_bytes': t['memory'].get('peak_allocated_bytes'),
            'profiling_status': prof.get('status'),
            'profiling_kernels': prof_tl.get('kernel_count') if require_profiling else None,
            'profiling_device_union_us_median': sorted(prof_union_vals)[len(prof_union_vals) // 2] if prof_union_vals else None,
            'profiling_kernel_names': prof_kernel_names if require_profiling else None,
            'directory': t.get('directory'),
        })
    return {
        'run_id': summary['run_id'],
        'status': summary['status'],
        'counts': summary['counts'],
        'comparisons': summary.get('comparisons', []),
        'sealed_files': len(manifest.get('files', {})),
        'tasks': rows,
    }


def summarize_full_matrix(run_dir: Path) -> dict:
    summary = read_json(run_dir / 'summary.json')
    tasks = summary.get('tasks') or []
    applicable = [t for t in tasks if t.get('status') != 'not-applicable']
    counts = dict(Counter(t.get('status') for t in tasks))
    by_oplib = {}
    for lib in ('nativetorch', 'flaggems'):
        sub = [t for t in applicable if t.get('oplib') == lib]
        by_oplib[lib] = dict(Counter(t.get('status') for t in sub))
    diag_counts = dict(Counter(t.get('diagnosis') for t in applicable if t.get('status') in ('blocked', 'failed', 'partial')))
    compact_rows = [
        {
            'case': t['case'],
            'dtype': t['dtype'],
            'oplib': t['oplib'],
            'status': t['status'],
            'routing': (t.get('routing') or {}).get('status'),
            'correctness': (t.get('correctness') or {}).get('status'),
            'diagnosis': t.get('diagnosis'),
            'median_us': (t.get('measurement') or {}).get('median_us'),
        }
        for t in applicable
    ]
    return {
        'run_id': summary['run_id'],
        'workload': summary.get('workload'),
        'total_tasks': len(tasks),
        'applicable_tasks': len(applicable),
        'not_applicable_tasks': len(tasks) - len(applicable),
        'counts': counts,
        'by_oplib': by_oplib,
        'non_passed_diagnoses': diag_counts,
        'elapsed_s': round(float(summary.get('elapsed_s', 0.0)), 2),
        'comparisons_count': len(summary.get('comparisons') or []),
        'rows': compact_rows,
    }


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    runs = work / 'runs'
    catalog_list = read_json(work / 'catalog-list.json')
    if len(catalog_list) != 52:
        raise AssertionError(f'expected 52 catalog cases, got {len(catalog_list)}')

    rep_groups = [
        ('rep-fp32', 6),
        ('rep-bf16', 4),
        ('rep-fp16', 2),
        ('rep-int32', 2),
        ('rep-int64', 2),
    ]
    rep_results = {}
    all_rep_tasks = []
    all_rep_comparisons = []
    for name, expected in rep_groups:
        rd = find_run_dir(runs / name)
        info = verify_passed_run(rd, expected, require_profiling=False)
        rep_results[name] = info
        all_rep_tasks.extend(info['tasks'])
        all_rep_comparisons.extend(info['comparisons'])

    prof_results = {}
    for name, expected in (('prof-abs', 2), ('prof-bmm', 2)):
        rd = find_run_dir(runs / name)
        prof_results[name] = verify_passed_run(rd, expected, require_profiling=True)

    rebuild_log = (work / 'report-rebuild.log').read_text(encoding='utf-8', errors='replace')
    if 'report.md' not in rebuild_log:
        raise AssertionError(f'single-run sealed report rebuild missing output path: {rebuild_log!r}')
    merge_neg_log = (work / 'report-merge-neg.log').read_text(encoding='utf-8', errors='replace')
    if 'aggregation requires recorded Docker image identity' not in merge_neg_log:
        raise AssertionError(f'local merge identity guard did not trigger as expected: {merge_neg_log!r}')

    diag_off_dir = find_run_dir(runs / 'diag-offline', prefix='diagnosis-')
    diag_offline = read_json(diag_off_dir / 'summary.json')
    if (not (diag_off_dir / 'report.md').is_file()
            or diag_offline.get('execution_status') != 'completed'
            or diag_offline.get('status') not in ('passed', 'partial')):
        raise AssertionError(f'offline diagnosis failed: exec={diag_offline.get("execution_status")} status={diag_offline.get("status")}')
    ref_replay = read_json(runs / 'ref-replay/reference-validation.json')
    if ref_replay.get('status') != 'passed':
        raise AssertionError(f'sealed reference-check failed: {ref_replay}')

    blocked_rd = find_run_dir(runs / 'neg-blocked')
    blocked_summary = read_json(blocked_rd / 'summary.json')
    blocked_tasks = blocked_summary.get('tasks') or []
    if len(blocked_tasks) != 1 or blocked_tasks[0].get('status') != 'blocked':
        raise AssertionError(f'expected negative blocked task, got {blocked_tasks}')
    diag_msg = str(blocked_tasks[0].get('diagnosis', ''))
    if 'dependency-blocked' not in diag_msg:
        raise AssertionError(f'expected dependency-blocked diagnosis, got {diag_msg!r}')
    neg_diag_dir = find_run_dir(runs / 'neg-blocked-diagnose', prefix='diagnosis-')
    neg_diag = read_json(neg_diag_dir / 'summary.json')
    if not (neg_diag_dir / 'report.md').is_file():
        raise AssertionError('missing report.md in neg-blocked-diagnose')

    out = {
        'catalog_case_count': len(catalog_list),
        'device': read_json(work / 'device.json'),
        'representative': {
            'operator_count': 8,
            'task_count': len(all_rep_tasks),
            'passed_count': sum(1 for t in all_rep_tasks if t['status'] == 'passed'),
            'comparisons_count': len(all_rep_comparisons),
            'groups': rep_results,
            'tasks': all_rep_tasks,
            'comparisons': all_rep_comparisons,
            'single_run_report_rebuild': 'passed',
            'local_merge_identity_guard': 'blocked_as_expected',
        },
        'profiling_timeline': prof_results,
        'diagnose': {
            'offline_status': diag_offline.get('status'),
            'offline_checks': len(diag_offline.get('checks') or []),
            'sealed_reference_check': ref_replay,
        },
        'negative_blocked': {
            'run_id': blocked_summary['run_id'],
            'summary_status': blocked_summary['status'],
            'task_status': blocked_tasks[0]['status'],
            'diagnosis': diag_msg,
            'offline_diagnose_status': neg_diag.get('status'),
            'offline_diagnose_checks': len(neg_diag.get('checks') or []),
        },
    }

    full_parent = runs / 'full-matrix'
    if full_parent.is_dir() and list(full_parent.glob('operation-*')):
        fm = summarize_full_matrix(find_run_dir(full_parent))
        (work / 'full_matrix_summary.json').write_text(
            json.dumps(fm, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )
        out['full_matrix'] = {k: v for k, v in fm.items() if k != 'rows'}

    (work / 'metrics.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Verified O1: {len(all_rep_tasks)}/16 representative tasks passed, 4/4 timeline profiling measured, diagnose+replay+negative blocked passed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
