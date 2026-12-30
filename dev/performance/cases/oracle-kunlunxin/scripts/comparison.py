"""P800 F02/F04/F06 receipts shared by the comparison workloads."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys


MODEL = "/workspace/models/Qwen3-Embedding-0.6B"
SCRIPTS = Path("/case/scripts")
OUT = Path("/case/out")
SIDES = ("ref", "cmp")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def cli(*args):
    proc = subprocess.run([sys.executable, "-B", "-m", "flagprof", *map(str, args)],
                          stdout=subprocess.PIPE, check=False)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout[-4096:])
        proc.check_returncode()
    return proc.stdout


def artifact(summary, kind, variant=None, rank=None):
    matches = [Path(a["path"]) for a in summary["artifacts"]
               if a["type"] == kind and (variant is None or a.get("variant") == variant)
               and (rank is None or a.get("rank") == rank)]
    require(len(matches) == 1, f"expected one {kind}/{variant}/{rank}, got {matches}")
    return matches[0]


def prepare(cards, count, *, components=False):
    os.chdir(OUT)
    scratch = OUT / "scratch"
    scratch.mkdir(mode=0o700)
    os.environ["TMPDIR"] = str(scratch)
    require(len(cards) == len(set(cards)) == count, "incorrect or duplicate P800 selection")
    require("XPU_EVENT_KL3_ENABLE" not in os.environ, "unexpected K-3 variable")
    require(os.environ.get("CUDA_VISIBLE_DEVICES") == ",".join(cards), "card visibility changed")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", OMP_NUM_THREADS="4",
                      TOKENIZERS_PARALLELISM="false", USE_FLAGGEMS="0")
    if components:
        os.environ.update(GEMS_VENDOR="kunlunxin", FLAGTREE_BACKEND="xpu")
    # The separate preflight process has already joined torch UUIDs with the
    # host inventory. Reuse its receipt without retaining a second XPU context.
    devices = read("device.json")["devices"]
    host = read(os.environ["FLAGPROF_P800_IDENTITY"])
    inventory = host["devices"]
    require(host["source"] == "xpu-smi" and [d["physical_id"] for d in inventory] == list(map(int, cards)),
            "physical devices differ from the host selection")
    require([d["logical_device"] for d in devices] == list(range(count))
            and len({d["uuid"] for d in inventory}) == count
            and all(all(d[field] == actual[field] for field in ("uuid", "pci_bdf", "host_device_node"))
                    for d, actual in zip(inventory, devices)),
            "logical devices differ from selected host UUID/PCI order")
    lock = read("versions.json")
    return dict(cards=list(map(int, cards)), logical_devices=[d["logical_device"] for d in devices],
                model_sha256=lock["model_sha256"], inputs_sha256=lock["inputs_sha256"])


def workflow(config, job, *settings):
    config = Path(config).resolve()
    job = Path(job)
    cmd = ["run", config, "--out", job.resolve(), *settings]
    Path(f"{job}-check.log").write_bytes(cli(*cmd, "--check"))
    Path(f"{job}-dry-run.json").write_bytes(cli(*cmd, "--dry-run", "--json"))
    Path(f"{job}-workflow.json").write_bytes(cli(*cmd, "--json", "--progress", "plain"))
    doc = read(job / "summary.json")
    require(doc["schema"] == "flagprof-workflow-summary/1" and doc["status"] == "complete"
            and doc["exit_code"] == 0 and doc["steps"]
            and all(s["exit_code"] == 0 for s in doc["steps"]), f"{job}: workflow incomplete")
    return doc


def runner(job, side, dtype, warmup, forwards, *, rank=None, backend=None):
    folder = Path(job) / "runs" / side / "runner-outputs"
    if rank is not None:
        folder /= f"rank-{rank}"
    doc = read(folder / "runner.json")
    ident = doc["oracle_identity"]
    lock = read("versions.json")
    require(doc["model"] == MODEL and ident["model_files"] == {"model.safetensors": lock["model_sha256"]}
            and ident["inputs_sha256"] == lock["inputs_sha256"], f"{folder}: model or input drift")
    require(ident["device"] == f"cuda:{rank or 0}" and ident["dtype"] == dtype
            and doc["batch_size"] == 1, f"{folder}: device, precision or batch changed")
    if backend:
        require(ident["rank"] == rank and ident["parallelism"]["world_size"] == 2
                and ident["comm_backend"] == ident["communication"]["backend"] == backend,
                f"{folder}: TP2 backend or rank mismatch")
        if backend == "flagcx":
            require(ident["communication"].get("source_sha256"), f"{folder}: missing FlagCX identity")
    record, = doc["runs"]
    outputs = record["outputs"]
    require(record["warmup"] == warmup and record["forwards"] == len(outputs) == forwards
            and all(o["finite"] and o["shape"] == [1, 1024] for o in outputs),
            f"{folder}: incomplete or nonfinite embedding outputs")
    for row in outputs:
        output = folder / row["file"]
        require(output.resolve().is_relative_to(folder.resolve()) and
                hashlib.sha256(output.read_bytes()).hexdigest() == row["sha256"],
                f"{folder}: output bytes do not match runner digest")
    elapsed = record["latencies_ns"]
    require(len(elapsed) == forwards and min(elapsed) > 0, f"{folder}: invalid latency")
    return dict(dtype=dtype, device=ident["device"], communication=ident.get("communication"),
                output_sha256=[o["sha256"] for o in outputs], output_finite=True,
                mean_ms=round(statistics.mean(elapsed) / 1e6, 3))


def activation(store, include, *, native=False):
    from flagprof.workflow.receipts import store_states
    state, = store_states(str(store))
    config = state["effective_config"]
    compiler = state.get("compiler_identity") or state["oracle_identity"]["compiler"]
    jit_calls = (state.get("compiler_execution") or {}).get("run_calls", 0)
    gems = state.get("flaggems_identity") or {}
    require(config["flaggems"] == ("on" if include else "off")
            and (config.get("flaggems_include") or []) == include, "incorrect FlagGems switch/list")
    require(compiler["provider"] == ("vendor" if native else "flagtree"), "compiler provider mismatch")
    if include:
        require(jit_calls > 0 and gems.get("source_sha256"), "FlagTree JIT or FlagGems source missing")
    return dict(run_id=store.name, flaggems=config["flaggems"], include=include, compiler=compiler,
                jit_calls=jit_calls, flaggems_source_sha256=gems.get("source_sha256"))


def inspect_accuracy(doc):
    require(doc["schema"] == "inspect/2" and doc["run"]["manifest_status"] == "complete"
            and doc["tensor"]["status"] == "available" and doc["tensor"]["verified_blobs"] > 0,
            "unverified accuracy Store")
    return doc["tensor"]["verified_blobs"]


def inspect_perf(doc):
    traces = doc.get("traces", [])
    require(doc["schema"] == "inspect/2" and doc["run"]["manifest_status"] == "complete"
            and traces and all(t["import_status"] == "complete" and t["integrity"] == "verified"
                               for t in traces), "unverified performance trace")
    count = sum(w.get("records", 0) for t in traces
                for w in ((t.get("read_report") or {}).get("writers") or {}).values())
    require(count > 0, "empty performance trace")
    return dict(run_id=doc["run"]["run_id"], traces=len(traces), trace_records=count)


def device_report(folder):
    panel = read(Path(folder) / "result.json")["results"]["perf.device"]
    events = sum(row["events"] for row in panel["data"])
    work_ns = sum(row.get("device_work_ns") or 0 for row in panel["data"])
    require(panel["status"] in ("ok", "partial") and events > 0 and work_ns > 0,
            f"{folder}: missing device timing")
    categories = [{k: row.get(k) for k in ("category", "events", "device_work_ns", "association_label")}
                  for row in panel["coverage"].get("headline", [])]
    return dict(status=panel["status"], device_events=events, device_work_ns=work_ns,
                categories=categories)


def html_counts(folder):
    folder = Path(folder)
    html = (folder / "report.html").read_text(encoding="utf-8")
    match = re.search(r'<script id="report-config" type="application/json">(.*?)</script>', html, re.S)
    require(match and "</html>" in html and json.loads(match[1])["meta"]["schema"] == "flagprof-result-view/1",
            f"{folder}: missing HTML report or invalid schema")
    for src in re.findall(r'<(?:script|link|img)\b[^>]*?\s(?:src|href)="([^"]+)"', html):
        require(src.startswith("data:") or (not src.startswith("/") and ".." not in src
                                           and (folder / src).is_file()), f"{folder}: missing offline asset {src}")
    counts = Counter()
    pattern = r'<script class="report-records" data-section="([^"]+)" type="application/json">(.*?)</script>'
    for section, body in re.findall(pattern, html, re.S):
        counts[section] += len(json.loads(body)["rows"])
    require(sum(counts.values()) > 0, f"{folder}: no offline records")
    return dict(counts)


def redraw(source, name):
    before = html_counts(source)
    target = Path(f"redrawn-{name}")
    cli("report", "render", "--source", source, "--out", target)
    require(html_counts(target) == before, f"{source}: offline row counts changed")
    return before


def archive(name, *stores):
    destination = Path(f"archive-{name}")
    cli("delivery", "publish", *stores, "--out", destination)
    verified = json.loads(cli("delivery", "verify", destination))
    require(verified["status"] == "verified" and verified["files"] > 0, f"invalid {name} archive")
    restored = json.loads(cli("delivery", "restore", destination, "--out", f"restored-inputs-{name}"))
    require(restored["status"] == "restored" and restored["files"] == verified["files"],
            f"{name}: incomplete archive restore")
    return verified, {k: Path(v) for k, v in restored["mapping"].items()}


def restored_by_id(mapping, originals):
    restored = {}
    for key, root in mapping.items():
        # A final-mode performance capture adds a separate capture.json
        # bundle to the delivery. Only Store roots have a run manifest.
        manifest = root / "manifest.json"
        if key.startswith("root-") and manifest.is_file():
            run_id = read(manifest)["run_id"]
            require(run_id not in restored, "duplicate restored Store ID")
            restored[run_id] = root
    require(len(restored) == len(originals) and set(restored) == {p.name for p in originals},
            "restored Store IDs changed")
    return restored


def perf_comparison(job, fields):
    report = Path(job) / "compare-report"
    doc = read(report / "result.json")
    pair, = doc["comparisons"]
    require(doc["schema"] == "device-comparison/1" and set(doc["declaration"]["differences"]) == fields,
            "unexpected performance declaration")
    metrics = doc["metric_comparisons"]
    valid = [m for m in metrics if m.get("comparison_status") == "comparable" and m.get("delta") is not None]
    require(pair["status"] == "comparable" and valid, "no comparable performance deltas")

    negative = Path("negative-perf")
    empty = Path("empty-declaration.json")
    empty.write_text('{"differences": []}\n')
    cli("report", "compare", "--reports", *[Path(job) / "runs" / s / "report" for s in SIDES],
        "--declare", empty, "--out", negative)
    neg = read(negative / "result.json")
    blocked, = neg["comparisons"]
    require(blocked["status"] == "not_comparable" and blocked.get("reasons")
            and all(m.get("delta") is None for m in neg["metric_comparisons"]),
            "undeclared comparison was not blocked")
    return dict(pair_status=pair["status"], declaration=doc["declaration"],
                comparable_metrics=len(valid), negative_undeclared=blocked["status"],
                blocking_reasons=blocked["reasons"], offline_html=redraw(report, "perf"))


def layer_summary(row):
    result = {k: row.get(k) for k in ("scope", "boundary", "digest_equal", "sample_cosine_min",
                                      "valid_elements", "differing_elements", "nonfinite_pair_mismatches")}
    result.update({k: item["value"] for k, item in (row.get("worst") or {}).items()})
    return result


def boundary_gaps(rows):
    # Both sides can miss the same boundary. Pair alignment alone cannot
    # establish that the fixed Qwen3 embedding graph was fully observed.
    expected = Counter([("<root>.embed_tokens", "out"), ("<root>", "pooled"), ("<root>", "output")]
                       + [(f"<root>.layers.{i}", "out") for i in range(28)])
    observed = Counter((r["scope"], r["boundary"]) for r in rows)
    return dict(missing=sorted(f"{s}/{b}" for s, b in (expected - observed).elements()),
                unexpected=sorted(f"{s}/{b}" for s, b in (observed - expected).elements()),
                incomplete=[f"{r['scope']}/{r['boundary']}" for r in rows if r["levels"] != ["full"]])


def precision_semantics(ops):
    """Verify the two specific sources of a partial op panel in 910C F02.

    Check the producer pattern consistent with a no-op FP32 cast. The
    panel describes recorded producers, not storage addresses.
    """
    rows = {r["call_key"]: r for r in ops["data"]}
    if not rows or len(rows) != len(ops["data"]):
        return False
    casts = residuals = 0
    for row in rows.values():
        if row["level"] != "full" or row["status"] != "ok":
            return False
        ref, cmp = row["input_sources_ref"], row["input_sources_cmp"]
        config, inputs = row["call_config_status"], row["input_status"]
        if config == "equal" and inputs in ("equal", "different") and ref == cmp:
            continue
        if (row["ref_dtype"], row["cmp_dtype"]) != ("torch.float32", "torch.bfloat16"):
            return False
        if (row["boundary"].startswith("op:aten::to.dtype/") and config in ("different", "expected_dtype_cast")
                and inputs in ("equal", "different") and ref == cmp and len(ref) == 1
                and ref[0] in rows and rows[ref[0]]["shape"] == row["shape"]):
            casts += 1
            continue
        if (row["boundary"].startswith("op:aten::add.Tensor/") and config == "equal"
                and inputs in ("misaligned_producer", "equal", "different") and len(ref) == len(cmp) == 2
                and ref[1] == cmp[1] and ref[1] in rows and ref[0] != cmp[0]):
            cast = rows.get(ref[0])
            if (cast and cast["boundary"].startswith("op:aten::to.dtype/")
                    and cast["scope"] == row["scope"]
                    and cast["shape"] == row["shape"] == rows[ref[1]]["shape"]
                    and (cmp[0] in rows or cmp[0] == row["scope"] + "#0#in/0#0")
                    and cast["ref_dtype"] == cast["cmp_dtype"] == "torch.float32"
                    and cast["input_sources_ref"] == cast["input_sources_cmp"] == [cmp[0]]):
                residuals += 1
                continue
        return False
    alignment = ops["coverage"]["alignment"]
    legacy = (casts == alignment.get("call_config_mismatch") == 5
              and residuals == alignment.get("misaligned_producer") == 2
              and not any(v for k, v in alignment.items()
                          if k not in ("call_config_mismatch", "misaligned_producer")))
    native_ok = (casts == alignment.get("expected_dtype_cast") == 5
                 and residuals == alignment.get("expected_noop_cast_producer") == 2
                 and not any(v for k, v in alignment.items()
                             if k not in ("expected_dtype_cast", "expected_noop_cast_producer")))
    return legacy or native_ok


def oracle_checks(oracle):
    gaps = oracle["boundary_gaps"]
    # The 910C criterion checks full layer and tensor coverage independently
    # of operator replay eligibility. Keep the product's original status.
    precision_only = (oracle["comparison_status"] == "partial" and oracle.get("op_status") == "partial"
                      and oracle.get("precision_semantics") is True
                      and oracle.get("declaration", {}).get("differences") == ["dtype"])
    complete = (not any(gaps.values()) and oracle["aligned"] and oracle["all_blobs_paired"]
                and oracle["first_status"] == "ok" and (oracle["comparison_status"] == "comparable" or precision_only))
    checks = {"all_31_boundaries_and_tensors_paired": complete}
    limits = []
    if complete and precision_only:
        limits.append("逐层与张量配对完整。跨精度的 5 处类型转换及 2 处残差来源差异使原生算子面板和总体保留 partial。")
    if not complete:
        limits.append(f"Oracle 实测 {oracle['paired_boundaries']} 个配对边界，"
                      f"首差异面板状态为 {oracle['first_status']}，整体为 {oracle['comparison_status']}。"
                      "详见 boundary_gaps、alignment 和两端核验数量。")
    return checks, limits


def oracle_panels(doc, *, native):
    require(doc["schema"] == "oracle-result/1" and doc["comparison_status"] in ("comparable", "partial")
            and doc["blocking_fields"] == [], "Oracle comparable status")
    panels = doc["results"]
    identity = panels["oracle.identity_diff"]
    fields = {"dtype"} if native else {"flaggems", "include"}
    require(identity["status"] == "ok" and set(doc["declaration"]["differences"]) == fields,
            "unexpected Oracle declaration")
    observed = {r["field"] for r in identity["data"] if r.get("declared") and not r["equal"]}
    require(fields <= observed and all(r["equal"] for r in identity["data"] if r["requirement"] == "must_equal"),
            "unmatched Oracle identities")
    layers = panels["oracle.layer"]
    rows = layers["data"]
    alignment = layers["coverage"]["alignment"]
    aligned = layers["status"] == "ok" and len(rows) == doc["paired_boundaries"] and all(
        alignment[k] == 0 for k in ("only_ref", "only_cmp", "misaligned_shape", "unscoped"))
    blocks = {r["scope"] for r in rows if re.fullmatch(r"<root>\.layers\.\d+", r["scope"])}
    final = [r for r in rows if r["scope"] == "<root>" and r["boundary"] == "output"]
    first = panels["oracle.first_divergence"]
    # Preserve partial reports for offline replay. oracle_checks rejects incomplete coverage.
    require(first["status"] in ("ok", "partial"), "first divergence panel unavailable")
    first_row, = first["data"]
    difference = first_row.get("first_inequal")
    if native:
        require(difference and difference.get("numeric_difference_observed"), "FP32/BF16 difference not observed")
    ops = panels["oracle.op_sensitivity"]
    require(ops["status"] in ("ok", "partial") and ops["data"], "operator sensitivity unavailable")
    precision = {}
    if native:
        settings = next(r for r in identity["data"] if r["field"] == "numerics")
        require(settings["ref"] == settings["cmp"] and settings["ref"]["mode"] == "reference"
                and settings["ref"]["deterministic_algorithms"] is True
                and settings["ref"]["bf16_reduced_precision_reduction"] is False
                and settings["ref"]["matmul_tf32"] is False, "expected reference numerics on both sides")
        precision = dict(numerics=settings["ref"],
                         precision_semantics=ops["coverage"]["alignment"] == alignment and precision_semantics(ops))
    routes = Counter(r["expected_route"]["impl"] for r in ops["data"]
                     if (r.get("expected_route") or {}).get("registered"))
    return dict(**precision, comparison_status=doc["comparison_status"], declaration=doc["declaration"],
                paired_tensors=doc["paired_tensors"], paired_boundaries=doc["paired_boundaries"],
                first_status=first["status"], aligned=aligned, alignment=alignment,
                block_count=len(blocks), boundary_gaps=boundary_gaps(rows),
                final_output=layer_summary(final[0]) if len(final) == 1 else None,
                first_divergence={k: difference.get(k) for k in
                                  ("scope", "boundary", "call_key", "max_abs", "relative_l2",
                                   "numeric_difference_observed")} if difference else None,
                op_count=len(ops["data"]), op_status=ops["status"], routed_ops=dict(routes),
                introduced=sum(bool(r.get("introduced")) for r in ops["data"]),
                replay_statuses=dict(Counter(r.get("replay_status") for r in ops["data"])))


def accuracy_comparison(job, include, *, layer, native=False):
    job = Path(job)
    wf = read(job / "summary.json")
    stores = {side: artifact(wf, "store", side) for side in SIDES}
    sides = {}
    for side, store in stores.items():
        dtype = "float32" if native and side == "ref" else "bfloat16"
        details = runner(job, side, dtype, 0, 1)
        receipt = read(store / "record-status.json")
        require(receipt["status"] == "complete" and receipt["exit_code"] == 0, "accuracy capture incomplete")
        verified = inspect_accuracy(read(artifact(wf, "inspection", side)))
        sides[side] = dict(**details, **activation(store, include if side == "cmp" else [], native=native),
                           verified_blobs=verified)
    report = job / "compare-report"
    doc = read(report / "result.json")
    result = oracle_panels(doc, native=native)
    result["sides"] = sides
    result["all_blobs_paired"] = all(s["verified_blobs"] == result["paired_tensors"] for s in sides.values())
    op_rows = doc["results"]["oracle.op_sensitivity"]["data"]
    require(all(r["call_key"].startswith(f"<root>.layers.{layer}") for r in op_rows),
            "operator scope differs from collection request")
    if include:
        require(set(result["routed_ops"]) == set(include), "missing requested FlagGems operators")
    cli("report", "oracle", "--ref", stores["ref"], "--cmp", stores["cmp"], "--out", "negative-oracle")
    neg = read("negative-oracle/result.json")
    blocked = {"dtype"} if native else {"flaggems", "include"}
    require(neg["comparison_status"] == "not_comparable" and neg["paired_tensors"] == 0
            and blocked <= set(neg["blocking_fields"])
            and neg["results"]["oracle.identity_diff"]["status"] == "unavailable"
            and neg["results"]["oracle.layer"]["status"] == "unavailable",
            "undeclared Oracle comparison did not block")
    result["negative_undeclared"] = dict(status=neg["comparison_status"], blocking_fields=neg["blocking_fields"])
    html = redraw(report, "oracle")
    require(html["oracle.identity_diff"] > 0 and html["oracle.layer"] == result["paired_boundaries"]
            and html["oracle.op_sensitivity"] == len(op_rows), "incomplete offline Oracle tables")
    result["offline_html"] = html
    return result, stores, doc


def restore_accuracy(wf, metrics, stores, doc, restored):
    args = []
    for side, original in stores.items():
        root = restored[original.name]
        verified = inspect_accuracy(json.loads(cli("inspect", root, "--verify", "--json")))
        require(verified == metrics["sides"][side]["verified_blobs"], "restored blob count drift")
        args.extend([f"--{side}", root])
    args.extend(["--declare", artifact(wf, "declaration")])
    cli("report", "oracle", *args, "--out", "restored-oracle")
    replayed = read("restored-oracle/result.json")
    for key in ("comparison_status", "paired_tensors", "paired_boundaries"):
        require(replayed[key] == doc[key], f"restored Oracle mismatch in {key}")
    for panel in ("oracle.layer", "oracle.first_divergence", "oracle.op_sensitivity"):
        require(replayed["results"][panel]["data"] == doc["results"][panel]["data"],
                f"restored Oracle panel differs: {panel}")
    return args


def finish(metrics, checks, artifacts, limitations=()):
    for path in artifacts:
        require(Path(path).exists() and Path(path).resolve().is_relative_to(OUT), f"invalid artifact {path}")
    verdict = dict(metrics=metrics, checks=checks, artifacts=[str(p) for p in artifacts], limitations=list(limitations))
    Path("verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
