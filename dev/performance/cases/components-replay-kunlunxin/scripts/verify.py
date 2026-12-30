"""F06. Match component A/B evidence, then replay two operators on their captured inputs."""
import json
from pathlib import Path
import sys

from comparison import (SCRIPTS, SIDES, accuracy_comparison, activation, archive, artifact, cli,
                        device_report, finish, html_counts, inspect_perf, oracle_checks, perf_comparison, prepare,
                        read, redraw, require, restore_accuracy, restored_by_id, runner, workflow)


INCLUDE = ["pow_tensor_scalar", "add"]
OPERATORS = {"softmax": "aten::softmax.int", "pow": "aten::pow.Tensor_Scalar"}


def replay_checks(oracle):
    checks, limits = oracle_checks(oracle)
    divergence = oracle["first_divergence"] or {}
    ready = oracle["replay_statuses"].get("replay_ready", 0)
    checks["numeric_component_divergence"] = divergence.get("numeric_difference_observed") is True
    checks["at_least_four_ready_calls"] = ready >= 4
    if not checks["numeric_component_divergence"]:
        limits.append("BF16 组件对照的首差异面板未观察到数值差异。")
    if not checks["at_least_four_ready_calls"]:
        limits.append(f"第 9 层观察到 {ready} 个 replay_ready 调用，未达到 4 个。")
    return checks, limits


def candidates(rows):
    # Only the product may declare a captured invocation replayable. Preserve
    # same-input observations instead of manufacturing a difference.
    ready = [row for row in rows if row.get("replay_status") == "replay_ready"]
    selected = {}
    for label, operator in OPERATORS.items():
        matches = [row for row in ready if f"#op:{operator}/" in row["call_key"]]
        if matches:
            best = max(matches, key=lambda r: (bool(r.get("introduced")), float(r.get("max_abs") or 0)))
            selected[label] = best["call_key"]
    return selected


def replay_result(doc, label, key, *, with_perf):
    panel = doc["results"]["oracle.replay"]
    rows = panel["data"]
    require(panel["status"] == "ok" and len(rows) == 2 and {r["input_side"] for r in rows} == set(SIDES),
            f"{label}: missing dual-input replay")
    require(rows[0]["input_digest"] != rows[1]["input_digest"], f"{label}: identical source inputs")
    results = {}
    for row in rows:
        require(row["valid"] and not row["reasons"] and row["call_key"] == key
                and all(row["self_reproduction"][s]["digest_equal"] for s in SIDES),
                f"{label}: failed side reproduction")
        routes = row["routes"]
        require(routes["ref"]["condition"] == "off" and routes["cmp"]["condition"] == "on"
                and all(not route["observation_errors"] for route in routes.values()),
                f"{label}: invalid route evidence")
        observed = routes["cmp"]["observed"]
        metrics = row["metrics"]
        if label == "pow":
            require(any(op["function"] == "pow_tensor_scalar" and op["key"] == "pow.Tensor_Scalar"
                        for op in observed), "pow: requested FlagGems implementation not observed")
        else:
            require(not observed and metrics["digest_equal"] and metrics["max_abs"] == 0,
                    "softmax: non-native route or self-introduced error")
        item = {k: metrics[k] for k in ("digest_equal", "max_abs", "relative_l2", "ulp_max")}
        item.update(observed=observed, self_reproduced=True)
        if with_perf:
            links = row["performance_links"]
            require({r["side"] for r in links} == set(SIDES)
                    and all(not r["identity_mismatches"] and r["call_key"] == key for r in links),
                    f"{label}: missing or mismatched performance Stores")
            item["links"] = {r["side"]: {k: r[k] for k in ("matched_rows", "route_agrees", "reasons")}
                             for r in links}
        results[row["input_side"]] = item
    return results


def run_replay(label, key, perf_stores):
    name = f"job-replay-{label}"
    config = Path("job-accuracy/compare-report/replay.yaml")
    require(config.is_file(), "missing replay workflow")
    wf = workflow(config, name, "--set", f"replay.call_key={key}",
                  "--set", f"replay.perf_ref_run={perf_stores['ref']}",
                  "--set", f"replay.perf_cmp_run={perf_stores['cmp']}")
    report = Path(name) / "report"
    results = replay_result(read(report / "result.json"), label, key, with_perf=True)
    stores = {s: artifact(wf, "replay-store", s) for s in SIDES}
    return dict(call_key=key, inputs=results, offline_html=redraw(report, label)), stores


def main(cards):
    metrics = prepare(cards, 1, components=True)
    perf = workflow(SCRIPTS / "compare_perf.yaml", "job-perf")
    acc = workflow(SCRIPTS / "compare_accuracy.yaml", "job-accuracy")
    oracle, acc_stores, doc = accuracy_comparison("job-accuracy", INCLUDE, layer=9)
    metrics["accuracy"] = oracle
    perf_stores = {s: artifact(perf, "store", s) for s in SIDES}
    sides = {}
    for side, store in perf_stores.items():
        target = runner("job-perf", side, "bfloat16", 1, 3)
        inspected = inspect_perf(read(artifact(perf, "inspection", side)))
        active = activation(store, INCLUDE if side == "cmp" else [])
        require(inspected["run_id"] == active["run_id"], "incorrect performance inspection")
        active.pop("run_id")
        require(all(active[k] == oracle["sides"][side][k]
                    for k in ("compiler", "flaggems", "include", "flaggems_source_sha256")),
                "performance and accuracy component identities differ")
        timings = device_report(Path("job-perf/runs") / side / "report")
        sides[side] = dict(**target, **inspected, **active, **timings)
    metrics["performance"] = dict(sides=sides, **perf_comparison("job-perf", {"flaggems", "include"}))

    checks, limitations = replay_checks(oracle)
    checks.update(fixed_input_and_outputs=True, oracle_and_component_routes=True,
                  performance_traces_and_comparison=True, undeclared_differences_rejected=True)
    artifacts = ["job-accuracy/compare-report", "job-perf/compare-report",
                 "negative-perf", "negative-oracle", "empty-declaration.json",
                 "redrawn-oracle", "redrawn-perf",
                 *[artifact(wf, "declaration").relative_to("/case/out") for wf in (acc, perf)]]
    selected = candidates(doc["results"]["oracle.op_sensitivity"]["data"])
    metrics["replays"] = {}
    replay_stores = {}
    for label, op in OPERATORS.items():
        if label not in selected:
            checks[f"replay_{label}"] = False
            limitations.append(f"第 9 层未产生满足重放条件的 {op} 调用，见 Oracle 逐算子状态。")
            continue
        result, stores = run_replay(label, selected[label], perf_stores)
        metrics["replays"][label] = result
        replay_stores[label] = stores
        checks[f"replay_{label}"] = True
        artifacts.extend([f"job-replay-{label}/report", f"redrawn-{label}"])

    # Archive the two source Stores, both replay pairs and both same-side
    # performance Stores. The restored analysis must not read a live Store.
    originals = [*acc_stores.values(), *perf_stores.values(),
                 *(store for pair in replay_stores.values() for store in pair.values())]
    verified, mapping = archive("components", *originals)
    restored = restored_by_id(mapping, originals)
    args = restore_accuracy(acc, oracle, acc_stores, doc, restored)
    for side, store in perf_stores.items():
        root = restored[store.name]
        recovered = inspect_perf(json.loads(cli("inspect", root, "--verify", "--json")))
        require(all(sides[side][key] == value for key, value in recovered.items()),
                "restored performance trace drift")
        args.extend([f"--perf-{side}-run", root])
    for label, stores in replay_stores.items():
        target = Path(f"restored-oracle-{label}")
        cli("report", "oracle", *args, "--replay-ref-run", restored[stores["ref"].name],
            "--replay-cmp-run", restored[stores["cmp"].name], "--out", target)
        recovered = replay_result(read(target / "result.json"), label, selected[label], with_perf=True)
        require(recovered == metrics["replays"][label]["inputs"], f"{label}: restored replay changed")
        html_counts(target)
        artifacts.append(target)
    metrics.update(archive=verified, restored_stores=len(restored))
    checks.update(archive_restored_and_recomputed=True, offline_html_redrawn=True)
    artifacts.extend(["archive-components", "restored-oracle"])
    finish(metrics, checks, artifacts, limitations)


if __name__ == "__main__":
    main(sys.argv[2:])
