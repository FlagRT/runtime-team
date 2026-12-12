"""Record PPU and Docker evidence, using explicit Docker device mappings."""

import csv
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


INSPECT = (
    '{"name":{{json .Name}},"privileged":{{.HostConfig.Privileged}},'
    '"devices":{{json .HostConfig.Devices}}}'
)

def record(directory, name, *command):
    result = subprocess.check_output(command, universal_newlines=True)
    (directory / name).write_text(result)
    return result


def device_number(path):
    try:
        attrs = os.stat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISCHR(attrs.st_mode):
        return os.major(attrs.st_rdev), os.minor(attrs.st_rdev)
    return None


def container_maps_device(container, device, number):
    for item in container["devices"] or []:
        source = os.path.realpath(item["PathOnHost"])
        if device_number(source) == number or device.startswith(source.rstrip("/") + "/"):
            return True
    return False


def capture(directory):
    directory.mkdir()
    record(directory, "ppu-smi.txt", "ppu-smi")
    cards = record(
        directory, "ppu-cards.csv", "ppu-smi",
        "--query-ppu=index,pci.bus_id,minor_number,memory.used,utilization.ppu",
        "--format=csv,noheader,nounits",
    )
    processes = record(
        directory, "ppu-processes.csv", "ppu-smi",
        "--query-compute-apps=pci.bus_id,pid", "--format=csv,noheader,nounits",
    )
    record(directory, "docker-ps.txt", "docker", "ps")
    ids = record(directory, "docker-ps-ids.txt", "docker", "ps", "-q", "--no-trunc").split()
    inspected = record(
        directory, "docker-inspect.jsonl", "docker", "inspect", "--format", INSPECT, *ids
    ) if ids else ""
    if not ids:
        (directory / "docker-inspect.jsonl").touch()
    containers = [json.loads(line) for line in inspected.splitlines()]
    current_ids = subprocess.check_output(["docker", "ps", "-q", "--no-trunc"]).split()
    if set(ids) != {value.decode() for value in current_ids}:
        raise RuntimeError("采集期间 Docker 运行容器列表发生变化")
    process_buses = {row[0].strip().lower() for row in csv.reader(processes.splitlines())}

    result = []
    nodes = {device_number(str(path)): str(path) for path in Path("/dev").glob("alixpu_ppu[0-9]*")}
    for row in csv.reader(cards.splitlines(), skipinitialspace=True):
        index, bus, minor, used, util = row
        # Use the driver minor to identify the node, even if its suffix differs from the index.
        major = device_number("/dev/alixpu")[0]
        number = (major, int(minor))
        device = nodes.get(number)
        if device is None:
            raise RuntimeError("Bus-Id {} 无匹配字符设备 {}".format(bus, number))
        result.append({
            "index": int(index), "bus_id": bus, "device": device,
            "major": major, "minor": int(minor), "used_mib": int(used),
            "utilization_percent": int(util), "has_process": bus.lower() in process_buses,
            "containers_with_explicit_mapping": [
                c["name"] for c in containers if container_maps_device(c, device, number)
            ],
        })
    if not result:
        raise RuntimeError("ppu-smi 未返回任何设备")
    (directory / "cards.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    cards = capture(Path(sys.argv[1]))
    if len(sys.argv) > 2:
        requested = sys.argv[2]
        for card in cards:
            if (requested == "auto" and card["index"] < 3) or (
                requested != "auto" and str(card["index"]) != requested
            ):
                continue
            if (
                # PTG_1 reports 2 MiB at idle, per stack.lock.thead-ppu.v1.yaml.
                card["used_mib"] <= 2 and card["utilization_percent"] == 0
                and not card["has_process"] and not card["containers_with_explicit_mapping"]
            ):
                print(card["index"], card["bus_id"], card["device"])
                break
        else:
            sys.exit("没有同时满足空闲基线及无其他容器显式映射条件的 PPU")
