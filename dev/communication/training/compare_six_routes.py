"""Rebuild the shareable six-model summary from two directories of rank receipts.

Each root contains ple, esmm, dlrm, onerec, qwen-text and qwen-vl. Raw
gradients and training examples remain local; only diagnostics are exported.
"""
import argparse
import json
from pathlib import Path

import torch
from run_tabular_case import summary
from run_checkpoint_pair import verify


def compare(hccl, flagcx):
    models = []
    for m in ("esmm", "dlrm", "ple", "onerec", "qwen-text", "qwen-vl"):
        runs = []
        for root, backend in ((hccl, "hccl"), (flagcx, "flagcx")):
            case = root/m
            small = m in ("esmm", "dlrm", "ple")
            checked = (summary if small else verify)(case)
            if (checked["platform"] != "ascend" or checked["backend"] != backend or
                    checked["model"] != m or checked["steps"] != (50 if small else 4)):
                raise ValueError(f"wrong evidence for {backend}/{m}")
            if small:
                raw = [json.loads((case/f"rank-{i}.json").read_text()) for i in (0, 1)]
                checked["rank_metrics"] = [
                    {k:r[k] for k in ("rank", "max_grad_norm", "first_local_loss", "last_local_loss")}
                    for r in raw]
            else:
                raw = [torch.load(case/f"rank-{i}.pt",map_location="cpu",weights_only=True) for i in (0,1)]
                checked["rank_metrics"] = [
                    {"rank":r["rank"], "max_grad_norm":max(v["grad_norm"] for v in r["trace"]),
                     "first_local_loss":r["trace"][0]["loss"], "last_local_loss":r["trace"][-1]["loss"]}
                    for r in raw]
            runs.append(checked)
        key = "final_sha256" if small else "final"
        if runs[0]["chip"] != runs[1]["chip"]:
            raise ValueError(f"chip differs between runs: {m}")
        # Cross-run bitwise reproducibility is separate from two-rank
        # consistency within a launch and from agreement with the CPU oracle.
        models.append({"model":m, "identical_final_parameters_across_routes":runs[0][key]==runs[1][key],
                       "runs":runs})
    return {"scope":"single-node two-device functional training; not convergence, TP/PP or performance",
            "platform":"Ascend 910C", "model_chip_cells":6, "route_cases":12, "models":models}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("hccl",type=Path)
    p.add_argument("flagcx",type=Path)
    a=p.parse_args()
    print(json.dumps(compare(a.hccl,a.flagcx),indent=2,allow_nan=False))
