"""Repeat the 910C deterministic projection on one visible P800."""
import argparse
import json
import time

import torch
import torch_xmlir
from flagprof import scope


def mark(event, requests):
    print(json.dumps(dict(probe_event=event, requests=requests,
                          raw_ns=time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW))), flush=True)


def main(mode):
    if torch.cuda.device_count() != 1:
        raise RuntimeError("one P800 must be visible")
    torch.cuda.set_device(0)
    values = torch.arange(8, dtype=torch.float32).reshape(2, 4).to("cuda:0")
    weight = torch.tensor([[1.0], [0.0], [-1.0], [2.0]], device="cuda:0")

    def project():
        if (values @ weight).flatten().tolist() != [4.0, 12.0]:
            raise RuntimeError("unexpected projection")

    project()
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
