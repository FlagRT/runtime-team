"""Check selected die and associate host NPU process IDs with Docker containers."""

import json
from pathlib import Path
import re
import subprocess
import sys


def output(*command):
    return subprocess.check_output(command, text=True)


DEVICE_PROBE = """\
import errno
import os
import sys

node = sys.argv[1]
try:
    os.close(os.open(node, os.O_RDWR))
except OSError as exc:
    sys.exit(f"open {node}: {errno.errorcode.get(exc.errno, exc.errno)} ({exc.strerror})")
print(f"open {node}: OK (O_RDWR)", flush=True)
import torch_npu
count = torch_npu.npu.device_count()
print(f"device_count={count}")
sys.exit(0 if count == 1 else 1)
"""


def probe_die(log_dir, image, die):
    node = f"/dev/davinci{die}"
    result = subprocess.run(
        ["docker", "run", "--rm", "--pull=never", "--runtime=runc", "--network=host",
         "--label", f"io.flagrt.device-probe={log_dir}", "--entrypoint", "python3",
         "--volume", "/usr/local/Ascend/driver:/usr/local/Ascend/driver:ro",
         "--device", node, "--device", "/dev/davinci_manager", "--device", "/dev/devmm_svm",
         "--device", "/dev/hisi_hdc", image, "-c", DEVICE_PROBE, node],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
    )
    (log_dir / f"device-probe-die-{die}.log").write_text(result.stdout)
    print(f"[INFO] die {die} device probe rc={result.returncode}\n{result.stdout}", end="")
    return result.returncode


def main(log_dir, image, dies):
    snapshot = output("npu-smi", "info")
    (log_dir / "npu-smi-before.txt").write_text(snapshot)
    health, processes = snapshot.split("Process id", 1)
    rows = {
        int(match[1]): (int(match[2]), match[0].strip())
        for match in re.finditer(
            r"^\|\s*\d+\s+(\d+)\s+\|[^|]*\|\s*\d+\s+\d+\s*/\s*\d+\s+(\d+)\s*/\s*\d+\s*\|",
            health, re.M,
        )
    }
    pids = {
        int(pid): int(npu)
        for npu, pid in re.findall(r"^\|\s*(\d+)\s+\d+\s*\|\s*(\d+)\s*\|", processes, re.M)
    }
    for die in dies:
        used, _ = rows[die]
        npu = die // 2
        count = sum(owner == npu for owner in pids.values())
        print(f"[INFO] die {die}: NPU {npu}, HBM {used} MiB, processes={count}")
        if count or used > 4096:
            raise ValueError(f"die {die} is occupied")
    ids = output("docker", "ps", "-q").split()
    containers = json.loads(output("docker", "inspect", *ids)) if ids else []
    snapshot = {container["Id"]: container["Name"].lstrip("/") for container in containers}
    (log_dir / "docker-before.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    for container in containers:
        name = container["Name"].lstrip("/")
        host = container["HostConfig"]
        mapped = {
            item["PathOnHost"] for item in host.get("Devices") or []
            if item["PathOnHost"].startswith("/dev/davinci")
        }
        privileged = host["Privileged"]
        shares = privileged or bool(mapped.intersection(f"/dev/davinci{die}" for die in dies))
        host_pids = {int(line.split()[0]) for line in output(
            "docker", "top", container["Id"], "-eo", "pid"
        ).splitlines()[1:] if line.strip()}
        active = sorted(pids.keys() & host_pids)
        print(f"[INFO] container={name} privileged={str(privileged).lower()} "
              f"shares_selected_dies={str(shares).lower()} npu_pids={active}")
        if shares and active:
            raise ValueError(f"{name} shares selected die and has an active NPU process")
    results = {die: probe_die(log_dir, image, die) for die in dies}
    if any(results.values()):
        raise ValueError(f"single-die device probe failed: {results}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1]), sys.argv[2], [int(d) for d in sys.argv[3:]]))
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"[FAIL] device preflight: {exc}")
