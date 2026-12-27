#!/usr/bin/env python3
"""Verify the baked wheels and the baked plugin patch of the Kunlun inference vLLM
image using short-lived, device-free containers.

The host side takes the version anchors from image.baseline.yaml, checks the
same things in the parent image, and pipes this file to the image's target
interpreter, so no source tree is mounted:

    python3 dev/images/kunlun-infer-vllm/v2/smoke.py
"""

import base64
from datetime import datetime, timezone
import errno
import hashlib
import importlib
import importlib.machinery
import importlib.util
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import signal
import stat
import subprocess
import sys
import sysconfig
import tempfile

# Top-level module of each baked wheel and the attribute carrying its component
# release. flagos-device-context has two deliberately independent axes:
# __component_version__ tracks the component release, __version__ the interface
# contract. flagrt-framework-adapter exposes no version attribute, so its only
# version axis is the distribution metadata.
WHEELS = (
    ("flagos-device-context", "runtime", "__component_version__"),
    ("flagmemory", "flagmemory", "__version__"),
    ("flagrt-framework-adapter", "flagrt_adapter", None),
)
# The parent is the vendor release image, pinned by its registry digest, which the
# build entry point checks before building. On this host the image ID and the registry
# digest are the same string; both are recorded and both are compared verbatim against
# the pinned value rather than one being derived from the other.
PARENT_DIGEST = "sha256:e180a0dd4267ebdfbce4ea5434710870a6ea7e96118457538cc02442907d54b1"
PARENT_REPO = ("harbor.baai.ac.cn/flagrelease-public/kunlunxin001-gems5.0.0-treenone-"
               "triton3.0.0-cx0.13.0-plugin0.2.0-vllm0.20.2-cp310-pt29-x64-v5.0.21.43")
PARENT_REF = f"{PARENT_REPO}@{PARENT_DIGEST}"
# A conda base: the target environment interpreter is not the python3 on PATH (that
# one is the miniconda base 3.13.11). Python 3.10.18.
PYTHON_BIN = "/root/miniconda/envs/python310_torch29_cuda/bin/python"
# Device nodes of this chip, used only to prove the probe cannot reach a card.
DEVICE_GLOB = "xpu*"

# The baked plugin patch. The plugin ships inside the base image as an editable install
# whose source tree is the path below, so the patched line is read from that tree, not
# from site-packages. The parent must still carry the pre-fix line, the target the fixed
# one; both are compared verbatim.
PLUGIN_SOURCE = "/workspace/vllm-plugin-FL/vllm_fl/worker/worker.py"
PLUGIN_DISPATCH_MARK = "isinstance(output, (ModelRunnerOutput"
PLUGIN_LINE_PRE_FIX = "if isinstance(output, (ModelRunnerOutput, NoneType)):"
PLUGIN_LINE_FIXED = ("if isinstance(output, (ModelRunnerOutput, AsyncModelRunnerOutput, "
                     "NoneType)):")
PLUGIN_IMPORT_RE = r"^from vllm\.v1\.outputs import .*AsyncModelRunnerOutput"

# Conditions of the device-free smoke, applied to the target and to the parent.
# The container has no device node mapped, so torch device-backend autoload is
# switched off for the framework adapter import. The target interpreter is Python
# 3.10, which has no safe path flag (3.11 and later only); the equivalent measure is
# isolated mode (-I, in PROBE_ARGS), which keeps the working directory and the user
# site directory off the search path and is proven in-process by sys.flags.isolated.
# PYTHONSAFEPATH is still passed so the recorded conditions stay comparable with the
# other legs; on this interpreter it is inert and isolated mode ignores it. Real-card
# samples use their own runtime environment and backend settings and inherit neither.
PROBE_ENV = {"TORCH_DEVICE_BACKEND_AUTOLOAD": "0", "PYTHONSAFEPATH": "1"}
PROBE_ARGS = ("-I",)
DOCKER_FLAGS = (
    "--rm", "--network=none", "--pull=never",
    *(f"--env={name}={value}" for name, value in PROBE_ENV.items()),
)
REQUIRED_FLAGS = ("--rm", "--network=none")
FORBIDDEN_FLAGS = (
    "--device", "--device-cgroup-rule", "--gpus", "--mount", "--privileged", "-v", "--volume",
)
RUN_LABEL = "flagrt.smoke.run"
EXPECTED_ENV = "FLAGRT_SMOKE_EXPECTED"
PROBE_ALARM_SECONDS = 300
HOST_TIMEOUT_SECONDS = PROBE_ALARM_SECONDS + 120
RESULT_PREFIX = "FLAGRT_SMOKE_RESULT="

# The probe opens MLU device nodes only to prove that it cannot. On a bare host
# the same call would reach a real device, so it is made inside a container only.
IN_CONTAINER = Path("/.dockerenv").is_file()


# ── In-container probe ───────────────────────────────────────────────────────


def site_roots():
    return {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}


def finder_name(finder):
    cls = finder if isinstance(finder, type) else type(finder)
    return f"{cls.__module__}.{cls.__name__}"


def holds(module, directory):
    """Whether a search path entry holds a top-level module of this name."""
    if (directory / module).is_dir():
        return True
    return any((directory / module).with_suffix(suffix).is_file()
               for suffix in importlib.machinery.all_suffixes())


def search_state(modules):
    """What the import system searches: the path, the safe-path flag, and the
    entries outside site-packages holding a same-named top-level module."""
    roots = site_roots()
    paths = [Path(entry or ".").resolve() for entry in sys.path]
    return {
        "executable": sys.executable,
        "python_version": platform.python_version(),
        "cwd": str(Path.cwd()),
        "safe_path": bool(getattr(sys.flags, "safe_path", 0)),
        "safe_path_supported": hasattr(sys.flags, "safe_path"),
        "isolated": bool(sys.flags.isolated),
        "no_user_site": bool(sys.flags.no_user_site),
        "ignore_environment": bool(sys.flags.ignore_environment),
        "cwd_on_sys_path": any(
            entry in ("", ".") or Path(entry).resolve() == Path.cwd()
            for entry in sys.path),
        "site_roots": sorted(str(root) for root in roots),
        "sys_path": list(sys.path),
        "resolved_sys_path": [str(path) for path in paths],
        "shadow_paths": {
            module: sorted(str(path) for path in paths
                           if path not in roots and holds(module, path))
            for module in modules
        },
        "meta_path": [finder_name(finder) for finder in sys.meta_path],
    }


def device_state():
    """Show that the probe process cannot reach an MLU: no device node is
    openable, and torch, when already imported, enumerates no device."""
    nodes = []
    for node in sorted(Path("/dev").glob(DEVICE_GLOB)):
        info = node.lstat()
        row = {"path": str(node), "character_device": stat.S_ISCHR(info.st_mode), "openable": None}
        if row["character_device"]:
            row.update(major=os.major(info.st_rdev), minor=os.minor(info.st_rdev))
        if IN_CONTAINER:
            try:
                descriptor = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as exc:
                row.update(openable=False, open_error=errno.errorcode.get(exc.errno, exc.errno))
            else:
                os.close(descriptor)
                row["openable"] = True
        nodes.append(row)
    state = {
        "in_container": IN_CONTAINER,
        "device_nodes": nodes,
        "device_openable": any(row["openable"] is True for row in nodes),
        "device_open_verified": all(row["openable"] is not None for row in nodes),
    }
    torch = sys.modules.get("torch")
    if torch is not None:
        # torch_xmlir exposes the XPU through the cuda device type; torch.xpu is the
        # unrelated built-in Intel namespace and is recorded only for completeness.
        state["torch"] = {"available": bool(torch.cuda.is_available()),
                          "device_count": torch.cuda.device_count()}
        if hasattr(torch, "xpu"):
            state["torch"]["builtin_xpu"] = {
                "available": bool(torch.xpu.is_available()),
                "device_count": torch.xpu.device_count()}
    return state


def plugin_patch_state(parent):
    """Read the dispatch line of the plugin source tree inside the image verbatim."""
    path = Path(PLUGIN_SOURCE)
    state = {"path": PLUGIN_SOURCE, "exists": path.is_file(), "sha256": None,
             "dispatch_lines": [], "imports_async_output": None}
    if state["exists"]:
        data = path.read_bytes()
        state["sha256"] = hashlib.sha256(data).hexdigest()
        source = data.decode("utf-8")
        state["dispatch_lines"] = [
            {"lineno": number, "text": line}
            for number, line in enumerate(source.splitlines(), 1)
            if PLUGIN_DISPATCH_MARK in line
        ]
        state["imports_async_output"] = bool(re.search(PLUGIN_IMPORT_RE, source, re.M))
    texts = [row["text"].strip() for row in state["dispatch_lines"]]
    criteria = {"source_present": state["exists"], "single_dispatch_line": len(texts) == 1}
    if parent:
        criteria["line_is_pre_fix"] = texts == [PLUGIN_LINE_PRE_FIX]
    else:
        criteria["line_is_fixed"] = texts == [PLUGIN_LINE_FIXED]
        criteria["async_output_imported"] = state["imports_async_output"] is True
    state["criteria"] = criteria
    state["pass"] = all(criteria.values())
    return state


def pip(*args):
    result = subprocess.run(
        [sys.executable, "-m", "pip", "--disable-pip-version-check", *args],
        capture_output=True, text=True, check=False,
    )
    return {"rc": result.returncode, "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip()}


def distributions(name):
    """Installed distributions answering to a name, with their provenance."""
    rows = []
    for dist in metadata.distributions(name=name):
        raw = dist.read_text("direct_url.json")
        rows.append((dist, {
            "version": dist.version,
            "location": str(Path(dist.locate_file("")).resolve()),
            "direct_url": json.loads(raw) if raw else None,
        }))
    return rows


def record_entry(dist, path):
    return next((entry for entry in dist.files or () if entry.locate().resolve() == path), None)


def record_hash_match(entry, path):
    if entry is None or entry.hash is None:
        return False
    digest = hashlib.new(entry.hash.mode, path.read_bytes()).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return encoded == entry.hash.value


def version_attributes(module):
    return {name: str(getattr(module, name))
            for name in ("__component_version__", "__version__") if hasattr(module, name)}


def native_libraries(dist):
    return sorted(str(entry) for entry in dist.files or () if ".so" in Path(str(entry)).suffixes)


def new_item(expected, kind):
    return {"kind": kind, "distribution": expected["distribution"], "module": expected["module"],
            "expected": expected, "imported": False, "measured": {}, "criteria": {},
            "pass": False, "error": None}


def run_check(item, check, expected):
    try:
        check(item, expected)
    except Exception as exc:
        item["error"] = f"{type(exc).__name__}: {exc}"
    item["pass"] = item["error"] is None and all(item["criteria"].values())
    return item


def check_parent_wheel(item, expected):
    measured, criteria = item["measured"], item["criteria"]
    measured["pip_show"] = pip("show", expected["distribution"])
    show = measured["pip_show"]
    criteria["pip_reports_not_found"] = (
        show["rc"] == 1 and not show["stdout"] and "Package(s) not found:" in show["stderr"]
        and expected["distribution"] in show["stderr"]
    )
    measured["distribution_count"] = len(distributions(expected["distribution"]))
    criteria["no_distribution"] = measured["distribution_count"] == 0
    spec = importlib.util.find_spec(expected["module"])
    measured["module_origin"] = None if spec is None else spec.origin
    criteria["module_not_found"] = spec is None


def check_installed_wheel(item, expected):
    measured, criteria = item["measured"], item["criteria"]
    rows = distributions(expected["distribution"])
    measured["distribution_count"] = len(rows)
    criteria["single_distribution"] = len(rows) == 1
    if len(rows) != 1:
        raise ValueError("expected one matching installed distribution")
    dist, info = rows[0]
    measured.update(info)
    criteria["version_match"] = info["version"] == expected["version"]
    archive = (info["direct_url"] or {}).get("archive_info") or {}
    measured["wheel_sha256"] = (archive.get("hashes") or {}).get("sha256")
    measured["wheel_url"] = (info["direct_url"] or {}).get("url")
    criteria["wheel_match"] = (
        measured["wheel_sha256"] == expected["wheel_sha256"]
        and str(measured["wheel_url"]).rsplit("/", 1)[-1] == expected["wheel_filename"]
    )
    module = importlib.import_module(expected["module"])
    item["imported"] = True
    path = Path(module.__file__).resolve(strict=True)
    measured["module_path"] = str(path)
    measured["module_version_attributes"] = version_attributes(module)
    if expected["version_attr"] is not None:
        attributes = measured["module_version_attributes"]
        measured["module_version_field"] = expected["version_attr"]
        measured["module_version"] = attributes.get(expected["version_attr"])
        criteria["module_version_match"] = measured["module_version"] == expected["version"]
    location = Path(info["location"])
    criteria["in_site_packages"] = location in site_roots() and location in path.parents
    owned = record_entry(dist, path)
    criteria["owned_by_distribution"] = owned is not None
    criteria["record_hash_match"] = record_hash_match(owned, path)
    measured["native_libraries"] = native_libraries(dist)


def finish_items(checks, payload, parent):
    """Path facts of every item, judged after all baked modules were imported
    because imports may extend the search path."""
    states = [payload["search_before_import"], payload["search_after_import"]]
    for item in checks:
        module = item["module"]
        shadow = {name: state["shadow_paths"][module]
                  for name, state in zip(("before_import", "after_import"), states)}
        item["measured"]["shadow_paths"] = shadow
        if not parent:
            item["criteria"]["shadow_paths_empty"] = not any(shadow.values())
        item["pass"] = item["error"] is None and all(item["criteria"].values())


def process_checks(payload):
    states = {name: payload[f"search_{name}"] for name in ("before_import", "after_import")}
    devices = {name: payload[f"device_{name}"] for name in ("before_import", "after_import")}
    measured = {
        "safe_path": {name: state["safe_path"] for name, state in states.items()},
        "safe_path_supported": {
            name: state["safe_path_supported"] for name, state in states.items()},
        "isolated": {name: state["isolated"] for name, state in states.items()},
        "no_user_site": {name: state["no_user_site"] for name, state in states.items()},
        "cwd_on_sys_path": {
            name: state["cwd_on_sys_path"] for name, state in states.items()},
        "in_container": {name: state["in_container"] for name, state in devices.items()},
        "device_nodes": {name: state["device_nodes"] for name, state in devices.items()},
        "device_openable": {
            name: state["device_openable"] for name, state in devices.items()},
        "torch": {name: state["torch"] for name, state in devices.items() if "torch" in state},
    }
    criteria = {
        # Python 3.10 has no safe path flag, so the equivalent measure is required and
        # its effect is asserted in-process: isolated mode on, user site off, and
        # neither the empty entry nor the working directory on the search path.
        "safe_path_equivalent_in_effect": all(
            (state["safe_path"] if state["safe_path_supported"] else
             (state["isolated"] and state["no_user_site"]))
            and not state["cwd_on_sys_path"]
            for state in states.values()),
        "no_device_access": (
            all(state["in_container"] and state["device_open_verified"]
                and not state["device_openable"] for state in devices.values())
            and all(row["available"] is False and row["device_count"] == 0
                    and (row.get("builtin_xpu") or {"available": False,
                                                    "device_count": 0}) ==
                    {"available": False, "device_count": 0}
                    for row in measured["torch"].values())
        ),
    }
    return {"measured": measured, "criteria": criteria, "pass": all(criteria.values())}


def container_probe(mode, expected):
    # The probe ends by itself even if an import hangs, so the container cannot outlive it.
    signal.alarm(PROBE_ALARM_SECONDS)
    parent = mode == "parent"
    modules = [spec["module"] for spec in expected["wheels"]]
    payload = {"mode": mode, "overall": "FAIL",
               "probe_env": {name: os.environ.get(name) for name in PROBE_ENV}}
    try:
        payload["search_before_import"] = search_state(modules)
        payload["device_before_import"] = device_state()
        wheel_check = check_parent_wheel if parent else check_installed_wheel
        checks = payload["checks"] = [
            run_check(new_item(spec, "wheel"), wheel_check, spec) for spec in expected["wheels"]
        ]
        payload["search_after_import"] = search_state(modules)
        payload["device_after_import"] = device_state()
        finish_items(checks, payload, parent)
        payload["process"] = process_checks(payload)
        payload["plugin_patch"] = plugin_patch_state(parent)
        payload["overall"] = "PASS" if (
            payload["process"]["pass"] and all(item["pass"] for item in checks)
            and payload["plugin_patch"]["pass"]
        ) else "FAIL"
    except Exception as exc:
        payload["error"] = f"{type(exc).__name__}: {exc}"
    print(RESULT_PREFIX + json.dumps(payload), flush=True)
    return 0 if payload["overall"] == "PASS" else 1


# ── Host driver ──────────────────────────────────────────────────────────────


def check_command(command):
    """The probe command must stay device-free, network-free and mount-free."""
    violations = [flag for flag in FORBIDDEN_FLAGS if flag in command]
    violations += [flag for flag in REQUIRED_FLAGS if flag not in command]
    if violations:
        raise ValueError(f"probe command violates the smoke conditions: {violations}")


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"docker {' '.join(args)} failed ({result.returncode}): {result.stderr.strip()}"
        )
    return result


def inspect(image):
    return json.loads(docker("image", "inspect", image).stdout)[0]


def container_ids():
    return set(docker("ps", "-a", "-q", "--no-trunc").stdout.split())


def expectations(baseline):
    """Version anchors come from the generated baseline only."""
    wheels = []
    for name, module, version_attr in WHEELS:
        entries = [entry for entry in baseline["baked_packages"] if entry["name"] == name]
        if len(entries) != 1:
            raise ValueError(f"baseline must list exactly one baked_packages entry for {name}")
        wheels.append({
            "distribution": name, "module": module, "version_attr": version_attr,
            "version": entries[0]["version"], "wheel_sha256": entries[0]["wheel"]["sha256"],
            "wheel_filename": entries[0]["wheel"]["filename"],
        })
    return {"wheels": wheels}


def identity(baseline, target, parent):
    """The images under test against the anchors, compared verbatim."""
    parent_layers = parent["RootFS"]["Layers"]
    parent_digests = [str(entry).rsplit("@", 1)[-1] for entry in parent.get("RepoDigests") or []]
    report = {
        "image": {
            "ref": baseline["image"]["ref"], "id": target["Id"], "created": target["Created"],
            "baseline_id": baseline["image"]["id"],
        },
        "parent_image": {
            "ref": PARENT_REF, "id": parent["Id"], "created": parent["Created"],
            "pinned_digest": PARENT_DIGEST, "repo_digests": parent.get("RepoDigests") or [],
            "baseline_base_digest": (baseline.get("base_image") or {}).get("digest"),
        },
        "layers": {"parent": len(parent_layers), "target": len(target["RootFS"]["Layers"])},
    }
    report["criteria"] = {
        "image_id_matches_baseline": target["Id"] == baseline["image"]["id"],
        # The vendor base is pinned by registry digest. On this host its image ID is
        # the same string as that digest, so both are compared against the pinned value
        # separately; neither reading is derived from the other.
        "parent_lists_pinned_digest": PARENT_DIGEST in parent_digests,
        "parent_id_matches_pinned_digest": parent["Id"] == PARENT_DIGEST,
        "baseline_base_digest_matches_pin": (
            (baseline.get("base_image") or {}).get("digest") == PARENT_DIGEST),
        "target_layers_start_with_parent_layers": (
            target["RootFS"]["Layers"][:len(parent_layers)] == parent_layers
        ),
    }
    report["pass"] = all(report["criteria"].values())
    return report


def comparison(loads, expected):
    """Parent against target for each baked item, from the two probe payloads."""

    def pick(mode, distribution, field):
        row = next((item for item in loads[mode].get("checks", [])
                    if item["distribution"] == distribution), None)
        return None if row is None else row["measured"].get(field)

    wheels = [{
        "distribution": spec["distribution"],
        "parent_distribution_count": pick("parent", spec["distribution"], "distribution_count"),
        "installed_version": pick("installed", spec["distribution"], "version"),
        "installed_module_path": pick("installed", spec["distribution"], "module_path"),
    } for spec in expected["wheels"]]
    plugin = {
        "parent": (loads["parent"].get("plugin_patch") or {}),
        "installed": (loads["installed"].get("plugin_patch") or {}),
    }
    criteria = {
        "absent_in_parent": all(row["parent_distribution_count"] == 0 for row in wheels),
        "installed_versions_match_baseline": all(
            row["installed_version"] == spec["version"]
            for row, spec in zip(wheels, expected["wheels"])
        ),
        # The patch is the only difference the two images may show in this file.
        "plugin_line_pre_fix_in_parent": [
            row["text"].strip() for row in plugin["parent"].get("dispatch_lines") or []
        ] == [PLUGIN_LINE_PRE_FIX],
        "plugin_line_fixed_in_target": [
            row["text"].strip() for row in plugin["installed"].get("dispatch_lines") or []
        ] == [PLUGIN_LINE_FIXED],
        "plugin_source_changed_by_patch": (
            bool(plugin["parent"].get("sha256")) and bool(plugin["installed"].get("sha256"))
            and plugin["parent"]["sha256"] != plugin["installed"]["sha256"]),
    }
    return {"wheels": wheels, "plugin_patch": plugin, "criteria": criteria}


def run_container(mode, image_id, source, expected, run_id, log):
    anchors = json.dumps(expected, separators=(",", ":"))
    command = [
        "docker", "run", *DOCKER_FLAGS,
        "--name", f"flagrt-smoke-{mode}-{run_id}", "--label", f"{RUN_LABEL}={run_id}",
        "--env", f"{EXPECTED_ENV}={anchors}",
        "-i", "--entrypoint", PYTHON_BIN, image_id, *PROBE_ARGS, "-", mode,
    ]
    check_command(command)
    log(f"$ {' '.join(command)}")
    result = subprocess.run(command, input=source, capture_output=True, text=True,
                            check=False, timeout=HOST_TIMEOUT_SECONDS)
    payload, stdout = None, []
    for line in result.stdout.splitlines():
        if line.startswith(RESULT_PREFIX):
            payload = json.loads(line[len(RESULT_PREFIX):])
        else:
            stdout.append(line)
    probe = {"command": command, "rc": result.returncode}
    log(f"[rc] {result.returncode}")
    if stdout:
        probe["stdout"] = "\n".join(stdout)
        log("[container stdout, result line omitted]")
        for line in stdout:
            log(f"  | {line}")
    if result.stderr.strip():
        probe["stderr"] = result.stderr.strip()
        log("[container stderr]")
        for line in result.stderr.strip().splitlines():
            log(f"  | {line}")
    if payload is None:
        probe["error"] = "the probe printed no result line"
        log(f"[ERROR] {probe['error']}")
    else:
        probe.update(overall=payload["overall"], checks=payload["checks"],
                     process=payload.get("process"),
                     plugin_patch=payload.get("plugin_patch"))
        if "error" in payload:
            log(f"[ERROR] {payload['error']}")
        log(f"[result] overall={payload['overall']}")
    return payload, probe


def write_text(path, text):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                     encoding="utf-8", newline="\n") as temp:
        temp.write(text)
    Path(temp.name).replace(path)
    path.chmod(0o644)


def run_host():
    import yaml

    script = Path(__file__).resolve()
    directory = script.parent
    evidence = directory / "evidence"
    parents = directory.parents
    repo = parents[3] if len(parents) > 3 else directory
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = []

    def log(line=""):
        lines.append(line)
        print(line, file=sys.stderr, flush=True)

    def shown(path):
        try:
            relative = Path(path).resolve().relative_to(repo)
        except ValueError:
            return str(path)
        return "<repo>" if str(relative) == "." else "<repo>/" + relative.as_posix()

    report = {"overall": "FAIL", "run_id": run_id, "error": None,
              "evidence": {"result": "summary.json", "run_log": "smoke-log.txt",
                           "load_evidence": "imports.json"},
              "conditions": {
                  "docker_flags": list(DOCKER_FLAGS),
                  "container": "short-lived (--rm), no network, no device mapping, no mount",
                  "note": "The probe environment is specific to this device-free smoke. Real-card "
                          "samples keep their own runtime environment and do not inherit it.",
              },
              "host": {"python": platform.python_version(), "kernel": platform.release(),
                       "docker_server": None}}
    loads = {}
    log(f"# cmd: python3 {shown(script)}")
    log(f"# cwd: {shown(Path.cwd())}")
    log(f"# run_id: {run_id}")
    log(f"# started: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')}")
    try:
        report["host"]["docker_server"] = docker(
            "version", "--format", "{{.Server.Version}}").stdout.strip()
        baseline = yaml.safe_load((directory / "image.baseline.yaml").read_text(encoding="utf-8"))
        expected = expectations(baseline)
        # The parent is this leg's own base image, named by the recipe's PARENT_IMAGE;
        # the baseline's base_image is the vendor base inherited through it.
        target, parent = inspect(baseline["image"]["ref"]), inspect(PARENT_REF)
        report["identity"] = identity(baseline, target, parent)
        log(f"[image] {target['Id']}  (baseline {baseline['image']['id']})")
        log(f"[parent] {parent['Id']}  (pinned digest {PARENT_DIGEST})")
        if not report["identity"]["pass"]:
            raise ValueError(
                "image identity differs from the generated baseline or the pinned parent")
        source = script.read_text(encoding="utf-8")
        before = container_ids()
        log(f"[containers] before={len(before)}")
        try:
            for mode, image_id in (("parent", parent["Id"]), ("installed", target["Id"])):
                payload, probe = run_container(mode, image_id, source, expected, run_id, log)
                loads[mode] = payload if payload is not None else probe
                report[mode] = probe
        finally:
            after = container_ids()
            residue = docker("ps", "-a", "--filter", f"label={RUN_LABEL}={run_id}",
                             "-q", "--no-trunc").stdout.split()
            report["containers"] = {
                "before": len(before), "after": len(after),
                "added": sorted(after - before), "removed": sorted(before - after),
                "probe_residue": residue,
            }
            log(f"[containers] after={len(after)} added={len(after - before)} "
                f"removed={len(before - after)} probe_residue={len(residue)}")
        report["comparison"] = comparison(loads, expected)
        report["overall"] = "PASS" if all((
            report["parent"].get("overall") == "PASS", report["parent"]["rc"] == 0,
            report["installed"].get("overall") == "PASS", report["installed"]["rc"] == 0,
            all(report["comparison"]["criteria"].values()),
            not residue,
        )) else "FAIL"
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        log(f"[ERROR] {report['error']}")
    report["recorded_at"] = datetime.now(timezone.utc).isoformat()
    exit_code = 0 if report["overall"] == "PASS" else 1
    log(f"# exit_code: {exit_code}")
    log(f"# ended: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')}")

    evidence.mkdir(exist_ok=True)
    write_text(evidence / "summary.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    write_text(evidence / "imports.json", json.dumps(
        {"run_id": run_id, "recorded_at": report["recorded_at"],
         "image": report.get("identity", {}).get("image"),
         "parent_image": report.get("identity", {}).get("parent_image"), **loads},
        ensure_ascii=False, indent=2) + "\n")
    write_text(evidence / "smoke-log.txt", "\n".join(lines) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2), end="")
    return exit_code


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("parent", "installed"):
        sys.exit(container_probe(sys.argv[1], json.loads(os.environ[EXPECTED_ENV])))
    if len(sys.argv) != 1:
        sys.exit("usage: python3 smoke.py")
    sys.exit(run_host())
