"""Check selected die and associate host NPU process IDs with Docker containers."""

import json
from pathlib import Path
import re
import subprocess
import sys


def output(*command):
    return subprocess.check_output(command, text=True)


def main(log_dir, dies):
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
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1]), [int(d) for d in sys.argv[2:]]))
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"[FAIL] device preflight: {exc}")
