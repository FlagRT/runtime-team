"""Negative controls: edit copies of parsed journals, never the training records."""
import argparse
import json
from pathlib import Path

from paired_training import read_records, verify_events
from ple_compare import verify_gradients


def replay(streams, validate, kind, index):
    def paired_payload(pair):
        for side in pair:
            side[index]["bytes"] += 4
            info = side[index]["ext"]["communication"]
            info["logical_input_bytes"] += 4
            info["logical_output_bytes"] += 4

    def missing_pair(pair):
        for side in pair:
            side.pop(index)
            for i, event in enumerate(side):
                event["group_seq"] = i

    cases = {
        "missing_peer": lambda p: p[1].pop(index),
        "wrong_device": lambda p: p[1][index].update(dev=p[0][index]["dev"]),
        "stale_sequence": lambda p: p[1][index].update(group_seq=index - 1),
        "call_error": lambda p: p[0][index]["ext"]["communication"].update(error="RuntimeError"),
        "wrong_size_on_both": paired_payload,
    }
    if kind == "gradients":
        cases.update(wrong_step=lambda p: p[0][index].update(step=index),
                     missing_both_and_resequenced=missing_pair,
                     missing_last_bucket=lambda p: p[1][index].update(last=False))
    else:
        cases.update(wrong_stage=lambda p: p[1][index].update(stage="eval"),
                     wrong_duration=lambda p: p[1][index].update(dur=0),
                     wrong_api=lambda p: p[1][index]["ext"]["communication"].update(api="other"))
    control = validate(streams)
    rejected = {}
    for name, change in cases.items():
        copy = json.loads(json.dumps(streams))
        change(copy)
        try:
            validate(copy)
        except ValueError as error:
            rejected[name] = str(error)
        else:
            raise AssertionError(f"{name}: false pass")
    return dict(control_events=control.get("rank_events", control.get("events")), rejected=rejected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ascend_vl", type=Path)
    parser.add_argument("p800_ple", type=Path)
    args = parser.parse_args()
    vl = read_records(args.ascend_vl, "events")
    first = next(i for i, event in enumerate(vl[0]) if event["stage"] == "sync")
    result = dict(
        scope="Offline mutations only. No device faults or process failures injected.",
        ascend_vl=replay(vl, lambda pair: verify_events(pair, "hccl"), "events", first),
        p800_ple=replay(read_records(args.p800_ple, "gradients"),
                        lambda pair: verify_gradients(pair, "kunlun", 56720, 1170),
                        "gradients", 1))
    print(json.dumps(result, indent=2))
