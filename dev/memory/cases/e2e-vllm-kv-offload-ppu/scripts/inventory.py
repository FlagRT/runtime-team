"""Capture the PTG_0 device state and keep Docker evidence limited to device access."""
import csv
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys


CARDS = set(range(16))
DEVICE = re.compile(r"^/dev/alixpu_ppu(\d+)$")


def capture_command(argv):
    return subprocess.check_output(argv, timeout=20, universal_newlines=True)


def mapped_cards(container):
    host = container["HostConfig"]
    if (host["Privileged"] or host.get("DeviceRequests")
            or host.get("DeviceCgroupRules") or host.get("Runtime") != "runc"):
        return CARDS, "privileged, broad device rule, or unresolved runtime"
    paths = [device["PathOnHost"] for device in host.get("Devices") or []]
    paths += [mount["Source"] for mount in container["Mounts"]]
    cards = set()
    for path in paths:
        path = os.path.realpath(path)
        if path in ("/", "/dev"):
            return CARDS, "host device tree accessible"
        match = DEVICE.fullmatch(path)
        if match:
            cards.add(int(match[1]))
    return cards, "explicit host paths"


def snapshot(out, phase):
    prefix = out / phase
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    raw_smi = capture_command(["ppu-smi"])
    Path(str(prefix) + ".ppu-smi.txt").write_text(raw_smi)
    cards_csv = capture_command([
        "ppu-smi", "--query-ppu=index,pci.bus_id,memory.used,utilization.ppu",
        "--format=csv,noheader,nounits",
    ])
    pids_csv = capture_command([
        "ppu-smi", "--query-compute-apps=pci.bus_id,pid", "--format=csv,noheader,nounits",
    ])
    Path(str(prefix) + ".cards.csv").write_text(cards_csv)
    Path(str(prefix) + ".pids.csv").write_text(pids_csv)
    docker_ps = capture_command(["docker", "ps", "--no-trunc", "--format",
                                 "{{.ID}}\t{{.Names}}\t{{.Image}}\t{{.Status}}"])
    Path(str(prefix) + ".docker-ps.txt").write_text(docker_ps)
    ids = [line.split("\t", 1)[0] for line in docker_ps.splitlines()]
    inspected = json.loads(capture_command(["docker", "inspect"] + ids)) if ids else []
    if set(ids) != set(capture_command(["docker", "ps", "-q", "--no-trunc"]).split()):
        raise RuntimeError("Docker inventory changed during inspect")
    if set(ids) != {container["Id"] for container in inspected}:
        raise RuntimeError("Docker inspect did not return every running container")

    cards = {}
    for index, bus, memory, util in csv.reader(cards_csv.splitlines(), skipinitialspace=True):
        cards[int(index)] = {"bus": bus.lower(), "memory_mib": int(memory),
                             "util_percent": int(util), "pids": [], "containers": []}
    by_bus = {card["bus"]: card for card in cards.values()}
    if set(cards) != CARDS or len(by_bus) != len(CARDS):
        raise RuntimeError("Expected 16 uniquely identified PTG_0 cards")
    for bus, pid in csv.reader(pids_csv.splitlines(), skipinitialspace=True):
        by_bus[bus.lower()]["pids"].append(int(pid))

    if "Processes:" not in raw_smi:
        raise RuntimeError("Expected a process table in ppu-smi")
    process_table = raw_smi.split("Processes:", 1)[1]
    for index, pid in re.findall(r"^\|\s*(\d+)\s+\S+\s+\S+\s+(\d+)\s+", process_table, re.M):
        pids = cards[int(index)]["pids"]
        if int(pid) not in pids:
            pids.append(int(pid))

    docker = []
    for container in inspected:
        host = container["HostConfig"]
        mapped, reason = mapped_cards(container)
        name = container["Name"].lstrip("/")
        docker.append({
            "name": name, "id": container["Id"], "privileged": host["Privileged"],
            "devices": host.get("Devices"), "device_requests": host.get("DeviceRequests"),
            "device_cgroup_rules": host.get("DeviceCgroupRules"), "runtime": host.get("Runtime"),
            "device_mounts": [mount for mount in container["Mounts"]
                              if mount["Source"] in ("/", "/dev")
                              or mount["Source"].startswith("/dev/")],
            "mapped_cards": sorted(mapped & CARDS), "mapping_basis": reason,
        })
        for index in mapped & CARDS:
            cards[index]["containers"].append(name)
    data = {"utc": timestamp, "cards": cards, "docker": docker}
    Path(str(prefix) + ".inventory.json").write_text(json.dumps(data, indent=2) + "\n")


def idle(card):
    return (card["memory_mib"] == 0 and card["util_percent"] == 0
            and not card["pids"] and not card["containers"])


def select(path, requested):
    cards = json.loads(path.read_text())["cards"]
    eligible = [str(index) for index in sorted(CARDS) if idle(cards[str(index)])]
    if requested == "auto" and eligible:
        print(eligible[0])
    elif requested in eligible:
        print(requested)
    else:
        print("No eligible PPU: 0 MiB, 0%, no process, no Docker mapping required",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    action, target, option = sys.argv[1:]
    if action == "snapshot":
        snapshot(Path(target), option)
    elif action == "select":
        sys.exit(select(Path(target), option))
    else:
        sys.exit(2)
