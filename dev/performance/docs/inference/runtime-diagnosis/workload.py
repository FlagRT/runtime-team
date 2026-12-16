"""Two repeatable short inference cases on the selected Ascend chip."""
import argparse
import json
import time

import torch
import torch_npu
from flagprof import scope


def mark(event, count):
    print(json.dumps({"probe_event": event, "requests": count,
                      "raw_ns": time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)}), flush=True)


def main(mode):
    torch.npu.set_device("npu:0")
    values = torch.arange(8, dtype=torch.float32).reshape(2, 4).to("npu:0")
    weight = torch.tensor([[1.0], [0.0], [-1.0], [2.0]], device="npu:0")

    def project():
        if (values @ weight).flatten().tolist() != [4.0, 12.0]:
            raise RuntimeError("unexpected projection")

    project()  # Complete first-use work before registering the measured scope.
    count = 0
    with torch.inference_mode(), scope("measure"):
        start = time.monotonic()
        paused = False
        while time.monotonic() - start < 19:
            project()
            count += 1
            if mode == "pause" and not paused and time.monotonic() - start >= 4:
                mark("pause_start", count)
                time.sleep(9)
                mark("resume", count)
                paused = True
            time.sleep(0.2)
        mark("finished", count)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("normal", "pause"))
    main(parser.parse_args().mode)
