"""F02. Two-sided precision and component Oracle on a fixed Qwen3 embedding."""
import sys

from comparison import (SCRIPTS, accuracy_comparison, archive, artifact, finish, oracle_checks, prepare,
                        require, restore_accuracy, restored_by_id, workflow)


def main(mode, cards):
    require(mode in ("native", "components"), "select a single Oracle group")
    native = mode == "native"
    metrics = prepare(cards, 1, components=not native)
    wf = workflow(SCRIPTS / f"{mode}.yaml", "job")
    require([s["id"] for s in wf["steps"]] == ["ref.record", "ref.inspect", "cmp.record",
                                              "cmp.inspect", "compare"], "unexpected Oracle steps")
    include = [] if native else ["mul", "rsqrt"]
    oracle, stores, doc = accuracy_comparison("job", include, layer=0, native=native)
    verified, mapping = archive("oracle", *stores.values())
    restored = restored_by_id(mapping, list(stores.values()))
    restore_accuracy(wf, oracle, stores, doc, restored)
    metrics.update(mode=mode, **oracle, archive=verified, restored="inspect+oracle-parity")
    checks, limits = oracle_checks(oracle)
    checks.update(fixed_input_and_outputs=True, two_accuracy_stores_verified=True,
                  oracle_four_panels=True, undeclared_difference_rejected=True,
                  archive_restored_and_recomputed=True, offline_html_redrawn=True)
    if not native:
        checks["flaggems_routes_and_flagtree_jit"] = True
    finish(metrics, checks, ["archive-oracle", "job/compare-report", "negative-oracle",
                             "redrawn-oracle", "restored-oracle",
                             artifact(wf, "declaration").relative_to("/case/out")], limits)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
