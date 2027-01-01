"""Verify F04 TP2 multi-card communication analysis (HCCL + FlagCX), comparison, archive and HTML."""
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stage(name):
    Path('stage').write_text(name)


def read(path):
    return json.loads(Path(path).read_bytes())


def cli(*args):
    return subprocess.check_output([sys.executable, '-B', '-m', 'flagprof', *args])


def offline_html(folder, *, expected_schema='flagprof-result-view/1', min_sections=1):
    folder = Path(folder)
    html_path = folder / 'report.html'
    require(html_path.is_file(), f'missing report.html in {folder}')
    text = html_path.read_text(encoding='utf-8')
    require('id="report-config"' in text and '</html>' in text, f'incomplete HTML in {folder}')
    config = json.loads(re.search(r'<script id="report-config" type="application/json">(.*?)</script>',
                                  text, re.S)[1])
    require(config['meta']['schema'] == expected_schema, f'unexpected HTML schema in {folder}')
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', text):
        require(src.startswith('data:') or (not src.startswith('/') and '..' not in src
                and (folder / src).is_file()), f'external/missing asset {src} in {folder}')
    sections = {}
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, text, re.S):
        batch = json.loads(body)

        def unpack(item):
            if not isinstance(item, list):
                return item
            vals = [unpack(v) for v in item[1:]]
            return vals if item[0] is None else dict(zip(batch['keys'][item[0]], vals))

        sections.setdefault(section, []).extend(unpack(r) for r in batch['rows'])
    require(len(sections) >= min_sections, f'HTML sections too few in {folder}: {list(sections)}')
    return {k: len(v) for k, v in sections.items()}


def summarize_group(report_dir, expected_backend, expected_allreduce=168):
    report_dir = Path(report_dir)
    doc = read(report_dir / 'result.json')
    require(doc['schema'] == 'flagprof-group-report/1', f'{expected_backend}: bad group schema')
    require(doc['backend'] == expected_backend, f'{expected_backend}: backend mismatch {doc["backend"]}')
    require(doc['execution_status'] == 'complete' and doc['status'] == 'complete' and not doc['issues'],
            f'{expected_backend}: incomplete group status={doc["status"]} issues={doc["issues"]}')
    require(doc['device_link_status'] == 'linked', f'{expected_backend}: device_link_status={doc["device_link_status"]}')
    require(doc['model_call_count'] == expected_allreduce and doc['paired_model_calls'] == expected_allreduce,
            f'{expected_backend}: model calls={doc["model_call_count"]} paired={doc["paired_model_calls"]}')

    counts = doc['rank_counts']
    require(len(counts) == 2 and [c['rank'] for c in counts] == [0, 1], f'{expected_backend}: rank_counts')
    for c in counts:
        require(c['allreduce'] == expected_allreduce and c['expected_allreduce'] == expected_allreduce
                and c['model_count_matches'] is True and c['forwards'] == 3
                and c['forward_phases'] == {'warmup': 1, 'measure': 2, 'unknown': 0}
                and c['model_call_phases'] == {'warmup': 56, 'measure': 112, 'unknown': 0}
                and c['device_linked_calls'] >= expected_allreduce
                and c['control_calls_count'] >= 1,
                f'{expected_backend}: rank {c["rank"]} count check failed: {c}')

    aligned_path = report_dir / 'exports/communication-aligned.jsonl'
    control_path = report_dir / 'exports/communication-control-calls.jsonl'
    aligned = [json.loads(line) for line in aligned_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    controls = [json.loads(line) for line in control_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    require(len(aligned) == expected_allreduce and len(controls) >= 2,
            f'{expected_backend}: aligned={len(aligned)} controls={len(controls)}')
    mins = [r['cross_rank_min_observed_ns'] for r in aligned]
    maxs = [r['cross_rank_max_observed_ns'] for r in aligned]
    diffs = [r['cross_rank_difference_ns'] for r in aligned]
    require(all(v is not None and v > 0 for v in mins) and all(v is not None and v >= 0 for v in diffs),
            f'{expected_backend}: invalid aligned comm durations')

    runner_summary = doc.get('runner_summary')
    require(runner_summary and len(runner_summary.get('sources', [])) == 2 and len(runner_summary.get('groups', [])) >= 2,
            f'{expected_backend}: missing runner_summary')

    rank_device_events = {}
    for rank in (0, 1):
        rr = read(report_dir / f'rank-{rank}/result.json')
        dev = rr['results']['perf.device']
        require(dev['status'] in ('ok', 'partial'), f'{expected_backend} rank-{rank} perf.device')
        total_events = sum(row.get('events', 0) for row in dev.get('data', []))
        require(total_events > 0, f'{expected_backend} rank-{rank} zero device events')
        headline = (dev.get('coverage') or {}).get('headline') or []
        by_cat = {}
        for h in headline:
            cat = h.get('category', 'unknown')
            by_cat.setdefault(cat, {'events': 0, 'device_work_ns': 0})
            by_cat[cat]['events'] += h.get('events', 0)
            by_cat[cat]['device_work_ns'] += h.get('device_work_ns', 0) or 0
        rank_device_events[str(rank)] = dict(status=dev['status'], events=total_events, by_category=by_cat)

    return dict(
        group_id=doc['group_id'],
        backend=doc['backend'],
        status=doc['status'],
        issues=doc['issues'],
        device_link_status=doc['device_link_status'],
        model_call_count=doc['model_call_count'],
        paired_model_calls=doc['paired_model_calls'],
        control_calls_count=len(controls),
        rank_counts=counts,
        rank_device_events=rank_device_events,
        aligned_stats=dict(
            count=len(aligned),
            min_observed_sum_ms=round(sum(mins) / 1e6, 3),
            max_observed_sum_ms=round(sum(maxs) / 1e6, 3),
            median_call_min_us=round(statistics.median(mins) / 1e3, 3),
            median_call_max_us=round(statistics.median(maxs) / 1e3, 3),
            median_diff_us=round(statistics.median(diffs) / 1e3, 3),
            max_diff_us=round(max(diffs) / 1e3, 3),
        ),
        runner_groups=runner_summary['groups'],
    )


def verify(die_a, die_b):
    stage('T04')
    summary = read('job/summary.json')
    lock = read('versions.json')
    device_info = read('device.json')

    side_runners = {}
    for side, backend in (('ref', 'hccl'), ('cmp', 'flagcx')):
        side_runners[backend] = {}
        for rank in (0, 1):
            candidates = sorted((Path('job/runs') / side / 'runner-outputs').rglob('runner.json'))
            matched = []
            for p in candidates:
                d = read(p)
                if d.get('oracle_identity', {}).get('rank') == rank:
                    matched.append((p, d))
            require(len(matched) == 1, f'{backend} rank {rank} runner.json count={len(matched)}')
            _, rdoc = matched[0]
            ident = rdoc['oracle_identity']
            require(ident['model_files']['model.safetensors'] == lock['model_sha256']
                    and ident['inputs_sha256'] == lock['inputs_sha256'],
                    f'{backend} rank {rank} model/input identity mismatch')
            require(ident['dtype'] == 'bfloat16' and ident['comm_backend'] == backend
                    and ident['parallelism']['world_size'] == 2 and rdoc['batch_size'] == 1,
                    f'{backend} rank {rank} TP2 identity mismatch')
            run_rec, = rdoc['runs']
            require(run_rec['warmup'] == 1 and run_rec['forwards'] == 2 and len(run_rec['outputs']) == 2
                    and all(o['finite'] and o['shape'] == [1, 1024] for o in run_rec['outputs']),
                    f'{backend} rank {rank} output check failed')
            side_runners[backend][str(rank)] = dict(
                device=ident['device'],
                comm_identity=ident.get('communication'),
                output_sha256=[o['sha256'] for o in run_rec['outputs']],
                mean_ms=round(statistics.mean(run_rec['latencies_ns']) / 1e6, 3) if run_rec.get('latencies_ns') else None,
            )
        require(side_runners[backend]['0']['output_sha256'] == side_runners[backend]['1']['output_sha256'],
                f'{backend} rank 0/1 output digest mismatch')
        if backend == 'flagcx':
            require(bool((side_runners[backend]['0']['comm_identity'] or {}).get('source_sha256')),
                    'flagcx source_sha256 missing')

    stage('T05')
    require(summary['schema'] == 'flagprof-workflow-summary/1' and summary['status'] == 'complete'
            and summary['exit_code'] == 0 and all(s['exit_code'] == 0 for s in summary['steps']),
            f'workflow incomplete: status={summary.get("status")} steps={[(s["id"], s["exit_code"]) for s in summary.get("steps", [])]}')
    inspects = {}
    for art in summary['artifacts']:
        if art['type'] == 'inspection':
            idoc = read(art['path'])
            require(idoc['schema'] == 'inspect/2' and idoc['run']['manifest_status'] == 'complete',
                    f'inspect failed: {art}')
            traces = idoc.get('traces', [])
            require(traces and all(t['import_status'] == 'complete' and t['integrity'] == 'verified' for t in traces),
                    f'trace integrity failed: {art}')
            trace_records = sum(
                w.get('records', 0)
                for t in traces
                for w in ((t.get('read_report') or {}).get('writers') or {}).values()
            )
            require(trace_records > 0, f'zero trace records: {art}')
            inspects[f"{art.get('variant')}-rank-{art.get('rank')}"] = dict(
                run_id=idoc['run']['run_id'],
                traces=len(traces),
                trace_records=trace_records,
            )
    require(len(inspects) == 4, f'expected 4 rank inspections, got {inspects}')

    stage('T06')
    hccl_summary = summarize_group('job/runs/ref/report', 'hccl', expected_allreduce=168)

    stage('T07')
    flagcx_summary = summarize_group('job/runs/cmp/report', 'flagcx', expected_allreduce=168)

    stage('T08')
    comp_dir = Path('job/compare-report')
    comp_doc = read(comp_dir / 'result.json')
    require(comp_doc['schema'] == 'device-comparison/1', f'unexpected compare schema: {comp_doc.get("schema")}')
    decl_diffs = set((comp_doc.get('declaration') or {}).get('differences', []))
    require({'comm_backend', 'communication'}.issubset(decl_diffs), f'unexpected declare: {decl_diffs}')
    pairs = comp_doc.get('comparisons', [])
    require(len(pairs) == 1 and pairs[0]['status'] == 'comparable', f'compare not comparable: {pairs}')
    mcomps = comp_doc.get('metric_comparisons', [])
    require(mcomps and any(m.get('comparison_status') == 'comparable' and m.get('delta') is not None for m in mcomps),
            'no comparable metric comparisons')

    neg_decl = Path('negative-empty-declare.json')
    neg_decl.write_text(json.dumps({'differences': []}) + '\n')
    neg_dir = Path('negative-undeclared')
    cli('report', 'compare', '--reports', 'job/runs/ref/report', 'job/runs/cmp/report',
        '--declare', str(neg_decl), '--out', str(neg_dir))
    neg_doc = read(neg_dir / 'result.json')
    neg_pairs = neg_doc.get('comparisons', [])
    require(len(neg_pairs) == 1 and neg_pairs[0]['status'] == 'not_comparable' and bool(neg_pairs[0].get('reasons')),
            f'negative undeclared compare did not block: {neg_pairs}')
    require(all(m.get('delta') is None for m in neg_doc.get('metric_comparisons', [])),
            'negative undeclared compare leaked numeric deltas')

    stage('T09')
    archives = {}
    for side, backend, orig in (('ref', 'hccl', hccl_summary), ('cmp', 'flagcx', flagcx_summary)):
        store_dir = Path('job/runs') / side / 'store'
        arch_dir = Path(f'archive-{backend}')
        rest_dir = Path(f'restored-{backend}')
        rep_dir = Path(f'restored-report-{backend}')
        cli('delivery', 'publish', str(store_dir), '--out', str(arch_dir))
        ver = json.loads(cli('delivery', 'verify', str(arch_dir)))
        require(ver['status'] == 'verified' and ver['files'] > 0, f'{backend} delivery verify failed')
        rest = json.loads(cli('delivery', 'restore', str(arch_dir), '--out', str(rest_dir)))
        group_root = Path(rest['mapping']['group'])
        cli('report', str(group_root / 'group.json'), '--out', str(rep_dir))
        rest_doc = read(rep_dir / 'result.json')
        require(rest_doc['backend'] == orig['backend'] and rest_doc['status'] == 'complete'
                and rest_doc['model_call_count'] == orig['model_call_count']
                and rest_doc['paired_model_calls'] == orig['paired_model_calls']
                and rest_doc['device_link_status'] == orig['device_link_status']
                and rest_doc['rank_counts'] == orig['rank_counts'],
                f'{backend} restored group report mismatch')
        archives[backend] = dict(verify=ver, restored_group=str(group_root), parity='exact')

    html_checks = {
        'hccl': offline_html('job/runs/ref/report'),
        'flagcx': offline_html('job/runs/cmp/report'),
        'compare': offline_html('job/compare-report'),
    }
    for name, src in (('hccl', 'job/runs/ref/report'), ('flagcx', 'job/runs/cmp/report'),
                      ('compare', 'job/compare-report')):
        redrawn = Path(f'redrawn-{name}')
        cli('report', 'render', '--source', src, '--out', str(redrawn))
        html_checks[f'{name}_redrawn'] = offline_html(redrawn)

    metrics = dict(
        dies=[int(die_a), int(die_b)],
        device=device_info,
        workflow_steps=[dict(id=s['id'], exit_code=s['exit_code'], elapsed_s=s.get('elapsed_s')) for s in summary['steps']],
        inspections=inspects,
        runners=side_runners,
        cross_backend_output_equal=(side_runners['hccl']['0']['output_sha256'] == side_runners['flagcx']['0']['output_sha256']),
        hccl=hccl_summary,
        flagcx=flagcx_summary,
        comparison=dict(
            schema=comp_doc['schema'],
            declaration=comp_doc['declaration'],
            pair_status=pairs[0]['status'],
            differences=pairs[0].get('differences', []),
            metric_comparisons=mcomps,
        ),
        negative_undeclared=dict(
            pair_status=neg_pairs[0]['status'],
            reasons=neg_pairs[0].get('reasons', []),
            differences=neg_pairs[0].get('differences', []),
        ),
        archives=archives,
        offline_html=html_checks,
    )
    Path('metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    verify(sys.argv[1], sys.argv[2])
