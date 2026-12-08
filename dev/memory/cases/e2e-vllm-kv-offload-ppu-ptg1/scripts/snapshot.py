"""Record PPU and Docker evidence, including effective device cgroup grants."""

import csv
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


INSPECT = (
    '{"name":{{json .Name}},"pid":{{.State.Pid}},'
    '"privileged":{{.HostConfig.Privileged}},"runtime":{{json .HostConfig.Runtime}},'
    '"devices":{{json .HostConfig.Devices}},"requests":{{json .HostConfig.DeviceRequests}},'
    '"rules":{{json .HostConfig.DeviceCgroupRules}},'
    '"mounts":[{{range $i, $m := .Mounts}}{{if $i}},{{end}}'
    '{"source":{{json $m.Source}},"destination":{{json $m.Destination}}}{{end}}]}'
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


def covers(rule, number):
    kind, pair, access = rule.split()
    major, minor = pair.split(":")
    return (
        kind in ("a", "c")
        and major in ("*", str(number[0]))
        and minor in ("*", str(number[1]))
        and bool(set("rw") & set(access))
    )


def container_covers(container, device, number):
    if container["privileged"] or container["requests"]:
        return True
    for key in ("cgroup_access", "rules"):
        if any(covers(rule, number) for rule in (container[key] or [])):
            return True
    for item in container["devices"] or []:
        source = os.path.realpath(item["PathOnHost"])
        if device_number(source) == number or device.startswith(source.rstrip("/") + "/"):
            return True
    for mount in container["mounts"]:
        source = os.path.realpath(mount["source"])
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
    access_lines = []
    for container in containers:
        cgroup = Path("/proc/{}/cgroup".format(container["pid"]))
        devices_group = next(
            (line.split(":", 2)[2] for line in cgroup.read_text().splitlines()
             if "devices" in line.split(":", 2)[1].split(",")),
            None,
        )
        # PTG_1 uses cgroup v1. A missing controller leaves effective grants unknown.
        if devices_group is None:
            raise RuntimeError("未找到 devices cgroup: {}".format(container["name"]))
        permit_file = Path("/sys/fs/cgroup/devices" + devices_group) / "devices.list"
        container["cgroup_access"] = permit_file.read_text().splitlines()
        for rule in container["cgroup_access"]:
            access_lines.append("{} {} {}".format(container["name"], permit_file, rule))
    (directory / "docker-device-cgroups.txt").write_text("\n".join(access_lines) + "\n")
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
            "containers_with_access": [
                c["name"] for c in containers if container_covers(c, device, number)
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
                card["used_mib"] <= 2 and card["utilization_percent"] == 0
                and not card["has_process"] and not card["containers_with_access"]
            ):
                print(card["index"], card["bus_id"], card["device"])
                break
        else:
            sys.exit("没有同时满足空闲基线及无其他容器授权条件的 PPU")
