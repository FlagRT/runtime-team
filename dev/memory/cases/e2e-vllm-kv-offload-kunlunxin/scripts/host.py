#!/usr/bin/env python3
"""Select one P800 card, run the isolated case and retain the result."""

import fcntl
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import subprocess
import tempfile
from datetime import datetime

CASE = Path(__file__).resolve().parents[1]
ROOT = CASE.parents[3]
# 固化物口径开关。形态沿用寒武纪验收入口
# dev/device-context/MLU590/probes/run_acceptance_cambricon.sh 的 `R=baked`：
#   · 不带 R（或 R=source）⇒ 行为与本入口原先逐字一致：v1/env/v1、FlagMemory 源树只读挂载、
#     PYTHONPATH=/workspace/FlagMemory 激活。
#   · R=baked ⇒ 验镜像里的制品：v2/env/v0、零组件仓挂载、每个 docker exec 带 PYTHONSAFEPATH=1
#     与空 PYTHONPATH，被测包在容器内实读目标解释器的 purelib 定位（加载位置断言经
#     dev/images/kunlun-operator-runtime/v3/env/v0/baked_origins.py，判据代码不随镜像固化）。
# 判据（单卡边界、两项清零、生成与 KV 写回检查点）一字未改；R=baked 只换运行环境与搜索路径。
R = os.getenv("R", "source")
if R not in ("source", "baked"):
    raise SystemExit("R must be 'source' (repo FlagMemory tree) or 'baked' (image-internal packages)")
BAKED = R == "baked"
ENV = ROOT / ("dev/images/kunlun-infer-vllm/v2/env/v0" if BAKED
              else "dev/images/kunlun-infer-vllm/v1/env/v1")
BAKED_ORIGINS = ROOT / "dev/images/kunlun-operator-runtime/v3/env/v0/baked_origins.py"
INTERPRETER = "/root/miniconda/envs/python310_torch29_cuda/bin/python"
FM_COMMIT = "3b7cdb1df0a59ea0dd935ab6fef0432ca7301dc6"
MODEL = Path(os.getenv("MODEL_DIR", "/data2/xliu969/models/Qwen2.5-1.5B"))
FM = Path(os.getenv("FLAGMEMORY_ROOT", Path.home() / "runtime-team/FlagMemory"))
# 固化物口径的产出另存：本样例 evidence/ 里的读数是 2026-12-12 在 P800-D 取的历史证据，
# 只许新增不许覆盖 ⇒ R=baked 必须显式给落点。
EVIDENCE = os.getenv("CASE_EVIDENCE_DIR")
if BAKED and not EVIDENCE:
    raise SystemExit("R=baked requires CASE_EVIDENCE_DIR so the case's historical evidence is kept")
EVIDENCE = Path(EVIDENCE).resolve() if EVIDENCE else CASE / "evidence"
LOG = Path(tempfile.mkdtemp(prefix=f"{CASE.name}-"))
ARTIFACTS = (
    "vllm.log", "models.json", "request.json", "response.json", "probe.json", "checkpoints.txt",
    *(f"w2x_marker_{name}.txt" for name in ("swap", "register", "diag", "transfers")),
)


def run(*args, **kwargs):
    return subprocess.run(args, text=True, check=True, **kwargs)


def capture(filename, *args):
    path = LOG / filename
    with path.open("w") as stream:
        run(*args, stdout=stream, stderr=subprocess.STDOUT, timeout=30)
    return path.read_text()


def pci_address(address):
    domain, suffix = address.lower().split(":", 1)
    return f"{int(domain, 16):04x}:{suffix}"


def device_nodes():
    nodes = {}
    for number in range(8):
        node = Path(f"/dev/xpu{number}")
        info = node.stat()
        if not stat.S_ISCHR(info.st_mode):
            raise RuntimeError(f"not an XPU character device: {node}")
        major, minor = os.major(info.st_rdev), os.minor(info.st_rdev)
        pci = Path(f"/sys/dev/char/{major}:{minor}/device").resolve(strict=True).name.lower()
        if pci in nodes:
            raise RuntimeError(f"multiple XPU device nodes report PCI address {pci}")
        nodes[pci] = (node, info.st_rdev)
    return nodes


def snapshot(when):
    xpu = capture(f"xpu-smi-{when}.txt", "xpu-smi")
    ps = capture(f"docker-ps-{when}.txt", "docker", "ps", "--no-trunc")
    ids = [line.split()[0] for line in ps.splitlines()[1:] if line.strip()]
    inspect = [json.loads(run("docker", "inspect", "--format", "{{json .HostConfig}}", cid,
                              capture_output=True).stdout) for cid in ids]
    names = [line.split()[-1] for line in ps.splitlines()[1:] if line.strip()]
    cards = {}
    for number, address, used, util in re.findall(
        r"^\|\s+(\d+)\s+P800[^|\n]*\|\s+([0-9a-fA-F:.]+)[^\n]*\n"
        r"[^\n]*?\|\s+(\d+)MiB\s*/\s*\d+MiB\s*\|\s+(\d+)%",
        xpu, re.MULTILINE,
    ):
        cards[int(number)] = {"pci_bus_id": pci_address(address),
                              "memory_mib": int(used), "util_percent": int(util),
                              "pids": [], "containers": []}

    if set(cards) != set(range(8)) or "| Processes:" not in xpu:
        raise RuntimeError("xpu-smi did not identify all eight P800 cards and the process table")
    nodes = device_nodes()
    if {card["pci_bus_id"] for card in cards.values()} != nodes.keys():
        raise RuntimeError("could not match xpu-smi cards to XPU device nodes by PCI address")
    devices = {}
    for card, state in cards.items():
        node, devices[card] = nodes[state["pci_bus_id"]]
        state["device_node"] = str(node)
    processes = xpu.split("| Processes:", 1)[1]
    for card, pid in re.findall(r"^\|\s+(\d+)\s+\S+\s+\S+\s+(\d+)\s+", processes, re.MULTILINE):
        cards[int(card)]["pids"].append(int(pid))

    for name, config in zip(names, inspect):
        all_cards = config["Privileged"] or config.get("DeviceRequests")
        paths = [Path(d["PathOnHost"]) for d in config.get("Devices") or []]
        paths += [Path(b.split(":", 1)[0]) for b in config.get("Binds") or []]
        paths += [Path(m["Source"]) for m in config.get("Mounts") or []
                  if m["Type"] == "bind"]
        direct = set()
        for path in paths:
            path = path.resolve()
            if path == Path("/dev"):
                all_cards = True
            for card in cards:
                if path == Path(cards[card]["device_node"]):
                    direct.add(card)
            try:
                device = path.stat()
            except OSError:
                continue
            if stat.S_ISCHR(device.st_mode):
                direct.update(card for card in cards if device.st_rdev == devices[card])
        for card, device in devices.items():
            for rule in config.get("DeviceCgroupRules") or []:
                kind, numbers, _ = rule.split()
                major, minor = numbers.split(":")
                if (kind in ("a", "c") and major in ("*", str(os.major(device)))
                        and minor in ("*", str(os.minor(device)))):
                    direct.add(card)
            if all_cards or card in direct:
                cards[card]["containers"].append(name)

    (LOG / f"device-mappings-{when}.json").write_text(json.dumps(cards, indent=2) + "\n")
    return cards, names


def idle(card):
    return not any(card[key] for key in ("memory_mib", "util_percent", "pids"))


def prepare_environment(project, device=None):
    import yaml

    config = yaml.safe_load((ENV / "docker-compose.yml").read_text())
    baseline = yaml.safe_load((ENV / "env.baseline.yaml").read_text())
    model = MODEL.resolve(strict=True)
    mounts = [(model, "/case-model")]
    if not BAKED:
        fm = FM.resolve(strict=True)
        commit = run("git", "-C", str(fm), "rev-parse", "HEAD", capture_output=True).stdout.strip()
        dirty = run("git", "-C", str(fm), "status", "--porcelain", capture_output=True).stdout
        if commit != FM_COMMIT or dirty:
            raise RuntimeError(f"requires clean FlagMemory at {FM_COMMIT}, found {commit}")
        mounts.insert(0, (fm, "/workspace/FlagMemory"))
    for filename in ("config.json", "tokenizer.json", "model.safetensors"):
        if not (model / filename).is_file():
            raise RuntimeError(f"model file is missing: {model / filename}")

    config["name"] = project
    config["x-flagrt"]["image_baseline"] = str((ENV / baseline["image"]["baseline"]).resolve())
    baseline["image"]["baseline"] = config["x-flagrt"]["image_baseline"]
    if not BAKED:
        baseline["mounted_repos"]["FlagMemory"]["host_path"] = str(fm)
        baseline["mounted_repos"]["FlagMemory"]["commit"] = FM_COMMIT
        baseline["mounted_repos"]["FlagMemory"].pop("info", None)
    service = config["services"]["runtime-xpu-infer"]
    service["container_name"] = project
    service["pull_policy"] = "never"
    if BAKED:
        # v2/env/v0 映射全部 8 张卡（容器内逻辑号 == 宿主物理号）。本入口的单卡边界判据一字
        # 未改；这里把派生环境收紧到只授予选中的那一张卡，使它满足同一条判据。
        service["devices"] = [f"{device}:{device}", "/dev/xpuctrl:/dev/xpuctrl"]
    service["volumes"] = [
        {"type": "bind", "source": str(source), "target": target,
         "read_only": True, "bind": {"create_host_path": False}}
        for source, target in mounts
    ]
    env_dir = LOG / "env"
    env_dir.mkdir()
    (env_dir / "docker-compose.yml").write_text(yaml.safe_dump(config, sort_keys=False))
    (env_dir / "env.baseline.yaml").write_text(yaml.safe_dump(baseline, sort_keys=False))
    return env_dir, baseline["image"]


def write_evidence(summary, snapshots):
    evidence = EVIDENCE
    evidence.mkdir(parents=True, exist_ok=True)
    for when, (cards, names) in snapshots.items():
        lines = [
            f"来源 {LOG}/xpu-smi-{when}.txt、docker-ps-{when}.txt、device-mappings-{when}.json",
            "截取范围：所有卡的显存、利用率、进程数与有效容器映射，以及 docker ps 容器名列。",
            "xpu-smi 索引\tPCI 地址\t设备节点\t显存 MiB\t利用率 %\tXPU 进程数\t映射容器",
        ]
        for card, state in cards.items():
            lines.append(f"{card}\t{state['pci_bus_id']}\t{state['device_node']}\t"
                         f"{state['memory_mib']}\t{state['util_percent']}\t"
                         f"{len(state['pids'])}\t{', '.join(state['containers']) or '无'}")
        lines += ["", "docker ps 容器名", *names]
        (evidence / f"occupancy-{when}.txt").write_text("\n".join(lines) + "\n")
    temp = evidence / ".summary.json.tmp"
    temp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    temp.replace(evidence / "summary.json")


def main():
    requested = os.getenv("XPU_CARD")
    preferred = int(requested) if requested is not None else 5
    if preferred not in range(8):
        raise ValueError("XPU_CARD must be a physical index from 0 to 7")
    project = "xliu969-fm-kv-e2e-" + LOG.name.rsplit("-", 1)[1].lower().replace("_", "z")
    snapshots = {}
    steps = dict.fromkeys(("card_available", "strict_container", "vllm_ready",
                           "inference", "connector_offload", "cleanup"), "NOT_RUN")
    summary = {
        "schema": "flagrt.case-summary/v1",
        "case": CASE.name,
        "executed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "log_dir": str(LOG),
        "runtime_team_commit": run("git", "-C", str(ROOT), "rev-parse", "HEAD",
                                   capture_output=True).stdout.strip(),
        "preferred_card": preferred,
        "selected_card": None,
        "container": None,
        "model_dir": str(MODEL),
        "flagmemory_target_commit": FM_COMMIT,
        "steps": steps,
        "result": "ERROR",
    }
    if BAKED:
        summary["caliber"] = "baked"
        summary["env_dir"] = str(ENV)
        summary["evidence_dir"] = str(EVIDENCE)
    stage = "card_available"
    compose = None
    compose_env = dict(os.environ)
    for key in ("COMPOSE_PROJECT_NAME", "COMPOSE_FILE", "COMPOSE_ENV_FILES", "COMPOSE_PROFILES",
                "COMPOSE_COMPATIBILITY", "XPU_EVENT_KL3_ENABLE"):
        compose_env.pop(key, None)
    print(f"证据目录 {LOG}", flush=True)
    # 落点先就位：source 口径下样例 evidence/ 本就存在（exist_ok 即原行为）；R=baked 的另存
    # 落点可能还不存在，不先建会让后面写 checkpoints.txt 落空。
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for filename in ("occupancy-before.txt", "occupancy-after.txt", "checkpoints.txt"):
        (EVIDENCE / filename).unlink(missing_ok=True)
    try:
        snapshots["before"] = snapshot("before")
        before, _ = snapshots["before"]
        candidates = [preferred] if requested is not None else [preferred, *(card for card in before if card != preferred)]
        card = next((card for card in candidates if idle(before[card])), None)
        if card is None:
            raise RuntimeError(f"候选索引 {candidates} 中没有显存、利用率和驱动计算进程均为零的卡")
        summary["selected_card"] = card
        summary["selected_pci_bus_id"] = before[card]["pci_bus_id"]
        device = Path(before[card]["device_node"])
        summary["selected_device_node"] = str(device)
        steps[stage] = "PASS"

        stage = "strict_container"
        env_dir, summary["image"] = prepare_environment(project, device)
        compose_env.update(XPU_CARD=device.name[3:], FLAGRT_WORKSPACE_ROOT=str(ROOT),
                           WORKSPACE_ROOT=str(ROOT))
        candidate_compose = ("docker", "compose", "-p", project, "--project-directory", str(env_dir),
                             "-f", str(env_dir / "docker-compose.yml"))
        plan = json.loads(run(*candidate_compose, "config", "--format", "json",
                              env=compose_env, capture_output=True).stdout)
        service = plan["services"]["runtime-xpu-infer"]
        expected_devices = {f"{device}:{device}", "/dev/xpuctrl:/dev/xpuctrl"}
        actual_devices = set()
        for item in service["devices"]:
            if isinstance(item, str):
                actual_devices.add(":".join(item.split(":")[:2]))
            else:
                actual_devices.add(f"{item['source']}:{item['target']}")
        if (actual_devices != expected_devices or service.get("privileged")
                or service.get("network_mode") != "none" or service.get("ports")):
            raise RuntimeError("compose configuration violates the single-card or network boundary")
        active, _ = snapshot("prelaunch")
        if not idle(active[card]) or (active[card]["pci_bus_id"], active[card]["device_node"]) != (
                summary["selected_pci_bus_id"], str(device)):
            raise RuntimeError(f"availability or PCI/device identity changed for xpu-smi index {card}")

        existing = run("docker", "ps", "-aq", "--filter",
                       f"label=com.docker.compose.project={project}", capture_output=True)
        if existing.stdout.strip():
            raise RuntimeError(f"compose project already exists: {project}")
        compose = candidate_compose
        summary["container"] = project
        with (LOG / "up-strict.log").open("w") as stream:
            run("bash", str(ROOT / "dev/lib/up.sh"), str(env_dir), "--strict",
                env=compose_env, stdout=stream, stderr=subprocess.STDOUT)
        container_id = run(*compose, "ps", "-q", "runtime-xpu-infer", env=compose_env,
                           capture_output=True).stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{12,64}", container_id):
            raise RuntimeError("the case container is absent")
        steps[stage] = "PASS"

        stage = "vllm_ready"
        interpreter = INTERPRETER
        exec_flags = ("-e", "PYTHONSAFEPATH=1", "-e", "PYTHONPATH=") if BAKED else ()
        if BAKED:
            # 加载位置断言：收集前（before_import）与用例执行前（before_checks）两个时点都断言
            # 三个组件来自镜像内 site-packages、发行包 RECORD 记录拥有、无同名遮蔽路径。
            # 判据脚本来自仓内，不随镜像固化。cwd 取 /，使脚本目录不等于工作目录。
            run("docker", "exec", container_id, "mkdir", "-p", "/tmp/flagrt-baked")
            run("docker", "cp", str(BAKED_ORIGINS), f"{container_id}:/tmp/flagrt-baked/baked_origins.py")
            with (LOG / "baked-origins.log").open("w") as log:
                run("docker", "exec", *exec_flags, "-w", "/", container_id,
                    interpreter, "-s", "/tmp/flagrt-baked/baked_origins.py",
                    "/tmp/flagrt-baked/imports.json", stdout=log, stderr=subprocess.STDOUT)
            run("docker", "cp", f"{container_id}:/tmp/flagrt-baked/imports.json", str(LOG / "imports.json"))
            summary["baked_imports"] = json.loads((LOG / "imports.json").read_text())
        try:
            with (CASE / "scripts/serve.py").open() as source, (LOG / "probe.log").open("w") as log:
                probe = subprocess.run(("docker", "exec", "-i", *exec_flags, container_id,
                                        interpreter, "-"),
                                       stdin=source, stdout=log, stderr=subprocess.STDOUT, timeout=600)
        finally:
            for filename in ARTIFACTS:
                subprocess.run(("docker", "cp", f"{container_id}:/tmp/fm-case/{filename}", str(LOG)),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        observed = json.loads((LOG / "probe.json").read_text())
        summary["service"] = observed
        for name in ("vllm_ready", "inference", "connector_offload"):
            steps[name] = observed["steps"][name]
        summary["result"] = {0: "PASS", 1: "FAIL", 2: "ERROR"}.get(probe.returncode, "ERROR")
        if "reason" in observed:
            summary["reason"] = observed["reason"]
        if (LOG / "checkpoints.txt").is_file():
            (EVIDENCE / "checkpoints.txt").write_text(
                f"来源 {LOG}/checkpoints.txt。截取范围为负载脚本采集的检查点。\n"
                + (LOG / "checkpoints.txt").read_text())
    except (Exception, KeyboardInterrupt) as exc:
        steps[stage] = "ERROR"
        summary["reason"] = str(exc) or type(exc).__name__
    finally:
        try:
            if compose is not None:
                with (LOG / "down.log").open("w") as stream:
                    down = (*compose, "down", "--timeout", "10")
                    if subprocess.run(down, env=compose_env, stdout=stream,
                                      stderr=subprocess.STDOUT).returncode:
                        run(*down, env=compose_env, stdout=stream, stderr=subprocess.STDOUT)
                remaining = capture("docker-ps-case-after.txt", "docker", "ps", "-aq",
                                    "--filter", f"label=com.docker.compose.project={project}")
                if remaining.strip():
                    raise RuntimeError(f"case containers remain: {remaining.strip()}")
        except Exception as exc:
            steps["cleanup"] = "ERROR"
            summary["cleanup_error"] = str(exc)
        try:
            snapshots["after"] = snapshot("after")
            if compose is not None:
                after = snapshots["after"][0][card]
                if not idle(after) or (after["pci_bus_id"], after["device_node"]) != (
                        summary["selected_pci_bus_id"], str(device)):
                    raise RuntimeError(f"could not verify xpu-smi index {card} returned to its idle state")
            if steps["cleanup"] != "ERROR":
                steps["cleanup"] = "PASS"
        except Exception as exc:
            steps["cleanup"] = "ERROR"
            summary["cleanup_error"] = str(exc)
        if steps["cleanup"] == "ERROR":
            summary["result"] = "ERROR"
        summary["created_container_attempted"] = compose is not None
        summary["docker_ps_names_unchanged"] = (
            "before" in snapshots and "after" in snapshots
            and set(snapshots["before"][1]) == set(snapshots["after"][1]))
        summary["device_occupancy_unchanged"] = (
            "before" in snapshots and "after" in snapshots
            and snapshots["before"][0] == snapshots["after"][0])
        write_evidence(summary, snapshots)
    if "reason" in summary:
        print(summary["reason"])
    print("overall:", summary["result"], flush=True)
    return {"PASS": 0, "FAIL": 1, "ERROR": 2}[summary["result"]]


def interrupt(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    lock = os.open(CASE, os.O_RDONLY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    raise SystemExit(main())
