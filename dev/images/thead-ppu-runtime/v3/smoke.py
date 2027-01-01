#!/usr/bin/env python3
"""Verify the baked wheels and the baked vllm-plugin-fl source install using
short-lived, device-free containers.

The host side takes the version anchors from image.baseline.yaml, checks the
same things in the parent image, and pipes this file to the image's target
interpreter, so no source tree is mounted:

    python3.11 dev/images/thead-ppu-runtime/v3/smoke.py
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
# vllm-plugin-fl is baked from source. Its version is the public version of the
# base tree's tag plus a local segment carrying the anchored commit; the image
# label records the same commit.
PLUGIN = {
    "repo_key": "vllm-plugin-FL",
    "distribution": "vllm-plugin-fl",
    "module": "vllm_fl",
    "public_version": "0.3.0rc2.post3",
    "commit_label": "io.flagrt.vllm_plugin_fl.ref",
    "base_tree": "/opt/vllm-plugin-FL",
    "fixed_file": "worker/worker.py",
    "fixed_text": "(ModelRunnerOutput, AsyncModelRunnerOutput, NoneType)",
}
# The build entry point admits this parent image ID before building. The
# baseline records the parent's reference only.
PARENT_ID = "sha256:6cd05dcdcf306fa292b1a9f766e92cdb6654a50a330323d4d672af8ce8108527"
PYTHON_BIN = "/usr/local/bin/python3"

# Conditions of the device-free smoke, applied to the target and to the parent.
# The container has no host driver library, so torch device-backend autoload is
# switched off for the framework adapter import (the image registers no torch
# device backend, so the switch changes nothing here). PYTHONSAFEPATH keeps the
# working directory off the search path. Real-card samples use their own runtime
# environment and backend settings and inherit neither.
PROBE_ENV = {"TORCH_DEVICE_BACKEND_AUTOLOAD": "0", "PYTHONSAFEPATH": "1"}
DOCKER_FLAGS = (
    "--rm", "--network=none", "--pull=never", "--runtime=runc",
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

# The probe opens PPU device nodes only to prove that it cannot. On a bare host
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
        "safe_path": bool(sys.flags.safe_path),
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
    """Show that the probe process cannot reach a PPU: no PPU device node is
    openable, and torch, when already imported, enumerates no device."""
    nodes = []
    for node in sorted(Path("/dev").glob("alixpu*")):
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
        "ppu_device_nodes": nodes,
        "ppu_device_openable": any(row["openable"] is True for row in nodes),
        "ppu_device_open_verified": all(row["openable"] is not None for row in nodes),
    }
    torch = sys.modules.get("torch")
    if torch is not None:
        state["torch"] = {"available": bool(torch.cuda.is_available()),
                          "device_count": torch.cuda.device_count()}
    return state


def pip(*args):
    result = subprocess.run(
        [sys.executable, "-m", "pip", "--disable-pip-version-check", *args],
        capture_output=True, text=True, check=False,
    )
    return {"rc": result.returncode, "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip()}


def editables_for_plugin():
    listing = pip("list", "--editable", "--format=json")
    rows = json.loads(listing["stdout"]) if listing["rc"] == 0 else []
    plugin_rows = [{"name": row["name"], "version": row["version"],
                    "location": row.get("editable_project_location")}
                   for row in rows if row["name"] == PLUGIN["distribution"]]
    return listing, plugin_rows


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


def fixed_lines(package_dir):
    """The worker file of a loaded plugin and the lines carrying the baked fix."""
    fixed = package_dir / PLUGIN["fixed_file"]
    if not fixed.is_file():
        return str(fixed), []
    lines = [line.strip() for line in fixed.read_text(encoding="utf-8").splitlines()
             if PLUGIN["fixed_text"] in line]
    return str(fixed), lines


def editable_wiring(site):
    """Files through which an editable install of the plugin is wired in."""
    names = [path.name for path in sorted(site.glob("*.pth"))
             if PLUGIN["base_tree"] in path.read_text(encoding="utf-8", errors="replace")]
    names += [path.name for path in sorted(site.glob("__editable__*"))
              if "vllm_plugin_fl" in path.name.lower().replace("-", "_")]
    return names


def git_head(root):
    """Commit a checkout points to, read from its .git without running git."""
    dot = Path(root) / ".git"
    if not dot.is_dir():
        return None
    head = (dot / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
    if not head.startswith("ref: "):
        return head or None
    ref = dot / head[5:]
    if ref.is_file():
        return ref.read_text(encoding="utf-8", errors="replace").strip() or None
    packed = dot / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[1] == head[5:]:
                return fields[0]
    return None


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


def load_plugin(item, measured):
    spec = importlib.util.find_spec(PLUGIN["module"])
    measured["module_origin"] = None if spec is None else spec.origin
    module = importlib.import_module(PLUGIN["module"])
    item["imported"] = True
    return Path(module.__file__).resolve(strict=True)


def check_installed_plugin(item, expected):
    measured, criteria = item["measured"], item["criteria"]
    rows = distributions(PLUGIN["distribution"])
    measured["distribution_count"] = len(rows)
    criteria["single_distribution"] = len(rows) == 1
    if len(rows) != 1:
        raise ValueError("expected one matching installed distribution")
    dist, info = rows[0]
    measured.update(info)
    criteria["version_match"] = info["version"] == expected["version"]
    direct = info["direct_url"] or {}
    measured["editable"] = bool((direct.get("dir_info") or {}).get("editable", False))
    criteria["non_editable"] = not measured["editable"]
    measured["pip_list_editable"], plugin_rows = editables_for_plugin()
    measured["editable_listing"] = plugin_rows
    criteria["not_listed_editable"] = (
        measured["pip_list_editable"]["rc"] == 0 and not plugin_rows
    )
    path = load_plugin(item, measured)
    measured["module_path"] = str(path)
    site = Path(info["location"])
    criteria["in_site_packages"] = site in site_roots() and site in path.parents
    owned = record_entry(dist, path)
    criteria["owned_by_distribution"] = owned is not None
    criteria["record_hash_match"] = record_hash_match(owned, path)
    measured["fixed_file"], measured["fixed_lines"] = fixed_lines(path.parent)
    fixed = Path(measured["fixed_file"])
    fixed_entry = record_entry(dist, fixed) if fixed.is_file() else None
    criteria["fixed_file_owned_by_distribution"] = fixed_entry is not None
    criteria["fixed_file_record_hash_match"] = record_hash_match(fixed_entry, fixed)
    criteria["fixed_line_present"] = bool(measured["fixed_lines"])
    measured["editable_wiring"] = editable_wiring(site)
    criteria["no_editable_wiring"] = not measured["editable_wiring"]
    measured["native_libraries"] = native_libraries(dist)


def check_parent_plugin(item, expected):
    measured, criteria = item["measured"], item["criteria"]
    rows = distributions(PLUGIN["distribution"])
    measured["distribution_count"] = len(rows)
    criteria["single_distribution"] = len(rows) == 1
    if len(rows) != 1:
        raise ValueError("expected one matching installed distribution")
    dist, info = rows[0]
    measured.update(info)
    criteria["version_match"] = info["version"] == expected["version"]
    direct = info["direct_url"] or {}
    measured["editable"] = bool((direct.get("dir_info") or {}).get("editable", False))
    measured["source_path"] = str(direct.get("url") or "").removeprefix("file://") or None
    criteria["editable_from_base_tree"] = (
        measured["editable"] and measured["source_path"] == PLUGIN["base_tree"]
    )
    measured["pip_list_editable"], plugin_rows = editables_for_plugin()
    measured["editable_listing"] = plugin_rows
    criteria["listed_editable_at_base_tree"] = measured["pip_list_editable"]["rc"] == 0 and any(
        row["location"] == PLUGIN["base_tree"] for row in plugin_rows
    )
    path = load_plugin(item, measured)
    measured["module_path"] = str(path)
    criteria["loaded_from_base_tree"] = Path(PLUGIN["base_tree"]) in path.parents
    measured["fixed_file"], measured["fixed_lines"] = fixed_lines(path.parent)
    measured["base_tree_git_head"] = git_head(PLUGIN["base_tree"])
    measured["editable_wiring"] = sorted(
        name for root in site_roots() for name in editable_wiring(root)
    )
    criteria["editable_wiring_present"] = bool(measured["editable_wiring"])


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
    plugin = checks[-1]
    measured, criteria = plugin["measured"], plugin["criteria"]
    base_tree = Path(PLUGIN["base_tree"])
    measured["base_tree_present"] = base_tree.is_dir()
    measured["base_tree_git_head"] = git_head(base_tree)
    measured["base_tree_on_sys_path"] = sorted({
        entry for state in states for entry in state["resolved_sys_path"]
        if Path(entry) == base_tree or base_tree in Path(entry).parents
    })
    measured["plugin_editable_finders"] = sorted({
        name for state in states for name in state["meta_path"]
        if "vllm_plugin_fl" in name.lower().replace("-", "_")
    })
    if not parent:
        criteria["base_tree_not_on_sys_path"] = not measured["base_tree_on_sys_path"]
        criteria["no_plugin_editable_finder"] = not measured["plugin_editable_finders"]
    for item in checks:
        item["pass"] = item["error"] is None and all(item["criteria"].values())


def process_checks(payload):
    states = {name: payload[f"search_{name}"] for name in ("before_import", "after_import")}
    devices = {name: payload[f"device_{name}"] for name in ("before_import", "after_import")}
    measured = {
        "safe_path": {name: state["safe_path"] for name, state in states.items()},
        "in_container": {name: state["in_container"] for name, state in devices.items()},
        "ppu_device_nodes": {name: state["ppu_device_nodes"] for name, state in devices.items()},
        "ppu_device_openable": {
            name: state["ppu_device_openable"] for name, state in devices.items()},
        "torch": {name: state["torch"] for name, state in devices.items() if "torch" in state},
    }
    criteria = {
        "safe_path": all(measured["safe_path"].values()),
        "no_ppu_device_access": (
            all(state["in_container"] and state["ppu_device_open_verified"]
                and not state["ppu_device_openable"] for state in devices.values())
            and all(row["available"] is False and row["device_count"] == 0
                    for row in measured["torch"].values())
        ),
    }
    return {"measured": measured, "criteria": criteria, "pass": all(criteria.values())}


def container_probe(mode, expected):
    # The probe ends by itself even if an import hangs, so the container cannot outlive it.
    signal.alarm(PROBE_ALARM_SECONDS)
    parent = mode == "parent"
    modules = [spec["module"] for spec in expected["wheels"]] + [PLUGIN["module"]]
    payload = {"mode": mode, "overall": "FAIL",
               "probe_env": {name: os.environ.get(name) for name in PROBE_ENV}}
    try:
        payload["search_before_import"] = search_state(modules)
        payload["device_before_import"] = device_state()
        wheel_check = check_parent_wheel if parent else check_installed_wheel
        plugin_check = check_parent_plugin if parent else check_installed_plugin
        checks = payload["checks"] = [
            run_check(new_item(spec, "wheel"), wheel_check, spec) for spec in expected["wheels"]
        ]
        plugin_expected = expected["plugin"]
        if parent:
            # The parent carries the base tree's tag: the public segment alone, no commit.
            plugin_expected = dict(
                plugin_expected, version=plugin_expected["version"].split("+")[0])
        plugin_item = new_item(plugin_expected, "source")
        checks.append(run_check(plugin_item, plugin_check, plugin_expected))
        payload["search_after_import"] = search_state(modules)
        payload["device_after_import"] = device_state()
        finish_items(checks, payload, parent)
        payload["process"] = process_checks(payload)
        payload["overall"] = "PASS" if (
            payload["process"]["pass"] and all(item["pass"] for item in checks)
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
    commit = baseline["baked_repos"][PLUGIN["repo_key"]]["commit"]
    plugin = {
        "distribution": PLUGIN["distribution"], "module": PLUGIN["module"], "commit": commit,
        "version": f"{PLUGIN['public_version']}+g{commit}",
    }
    return {"wheels": wheels, "plugin": plugin}


def identity(baseline, expected, target, parent):
    """The images under test against the anchors, compared verbatim."""
    labels = target["Config"].get("Labels") or {}
    parent_layers = parent["RootFS"]["Layers"]
    label = PLUGIN["commit_label"]
    report = {
        "image": {
            "ref": baseline["image"]["ref"], "id": target["Id"], "created": target["Created"],
            "baseline_id": baseline["image"]["id"],
        },
        "parent_image": {
            "ref": baseline["base_image"]["ref"], "id": parent["Id"], "created": parent["Created"],
            "pinned_id": PARENT_ID,
        },
        "plugin_commit_label": {
            "label": label, "measured": labels.get(label),
            "baseline_commit": expected["plugin"]["commit"],
        },
        "layers": {"parent": len(parent_layers), "target": len(target["RootFS"]["Layers"])},
    }
    report["criteria"] = {
        "image_id_matches_baseline": target["Id"] == baseline["image"]["id"],
        "parent_id_matches_pin": parent["Id"] == PARENT_ID,
        "commit_label_matches_baseline": labels.get(label) == expected["plugin"]["commit"],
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
    name = PLUGIN["distribution"]
    parent_version = pick("parent", name, "version")
    installed_version = pick("installed", name, "version")
    local = None
    if installed_version and "+" in installed_version:
        local = installed_version.split("+", 1)[1]
    plugin = {
        "parent_version": parent_version,
        "installed_version": installed_version,
        "parent_editable": pick("parent", name, "editable"),
        "installed_editable": pick("installed", name, "editable"),
        "parent_source_path": pick("parent", name, "source_path"),
        "installed_location": pick("installed", name, "location"),
        "parent_module_path": pick("parent", name, "module_path"),
        "installed_module_path": pick("installed", name, "module_path"),
        "parent_base_tree_git_head": pick("parent", name, "base_tree_git_head"),
        "installed_base_tree_git_head": pick("installed", name, "base_tree_git_head"),
        "parent_fixed_lines": pick("parent", name, "fixed_lines"),
        "installed_fixed_lines": pick("installed", name, "fixed_lines"),
        "parent_editable_wiring": pick("parent", name, "editable_wiring"),
        "installed_editable_wiring": pick("installed", name, "editable_wiring"),
    }
    plugin["criteria"] = {
        "public_version_equal": bool(parent_version) and (
            parent_version.split("+")[0] == (installed_version or "").split("+")[0]
        ),
        "local_segment_is_baseline_commit": local == f"g{expected['plugin']['commit']}",
        # The parent must show the finder, otherwise an empty list in the target proves nothing.
        "editable_finder_only_in_parent": (
            bool(pick("parent", name, "plugin_editable_finders"))
            and not pick("installed", name, "plugin_editable_finders")
        ),
    }
    return {"wheels": wheels, "plugin": plugin}


def run_container(mode, image_id, source, expected, run_id, log):
    anchors = json.dumps(expected, separators=(",", ":"))
    command = [
        "docker", "run", *DOCKER_FLAGS,
        "--name", f"flagrt-smoke-{mode}-{run_id}", "--label", f"{RUN_LABEL}={run_id}",
        "--env", f"{EXPECTED_ENV}={anchors}",
        "-i", "--entrypoint", PYTHON_BIN, image_id, "-", mode,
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
                     process=payload.get("process"))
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
        target, parent = inspect(baseline["image"]["ref"]), inspect(baseline["base_image"]["ref"])
        report["identity"] = identity(baseline, expected, target, parent)
        log(f"[image] {target['Id']}  (baseline {baseline['image']['id']})")
        log(f"[parent] {parent['Id']}  (pinned {PARENT_ID})")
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
            all(report["comparison"]["plugin"]["criteria"].values()),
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
        sys.exit("usage: python3.11 smoke.py")
    sys.exit(run_host())
