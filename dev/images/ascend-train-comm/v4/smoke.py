#!/usr/bin/env python3
"""Verify the baked wheels using short-lived, device-free containers."""

import base64
from datetime import datetime, timezone
import hashlib
import importlib
from importlib import metadata
import json
from pathlib import Path
import site
import subprocess
import sys
import tempfile

# The FlagRT/flagos-device-context runtime-v0.4.0 release notes specify two
# deliberately independent axes: __component_version__ tracks the component
# release, while __version__ tracks the interface contract.
PACKAGES = (
    ("flagos-device-context", "runtime", "0.4.0", "__component_version__"),
    ("flagmemory", "flagmemory", "0.3.0", "__version__"),
    ("flagrt-framework-adapter", "flagrt_adapter", "0.4.0", None),
    ("cann-shmem", None, "1.6.0", None),
)
PARENT_REF = "flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-arm64"
PARENT_ID = "sha256:e13a15d0d02b86e9cd7b1656df3c6b52838c258f270b6b894a91c2b074da5f15"
PYTHON_BIN = "/usr/local/python3.11.15/bin/python3"
# The device-free smoke environment has no host driver libraries. Disable
# torch backend autoload so importing the adapter does not try to load FlagCX.
DOCKER_FLAGS = (
    "--network=none", "--pull=never", "--runtime=runc",
    "--label=io.flagrt.probe=ascend-train-v4-smoke",
    "--env", "TORCH_DEVICE_BACKEND_AUTOLOAD=0",
)
RESULT_PREFIX = "FLAGRT_SMOKE_RESULT="


def pip_show(item):
    result = subprocess.run(
        [sys.executable, "-m", "pip", "show", item["distribution"]],
        capture_output=True, text=True, check=False,
    )
    item["pip_show"] = {
        "rc": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }
    return result


def check_parent(item):
    result = pip_show(item)
    item["parent_distribution_absent"] = (
        result.returncode == 1
        and not result.stdout.strip()
        and "Package(s) not found:" in result.stderr
        and item["distribution"] in result.stderr
    )
    if not item["parent_distribution_absent"]:
        raise ValueError("anchored parent did not prove absence of the distribution")


def site_package_roots():
    return [Path(p).resolve() for p in site.getsitepackages() if Path(p).name == "site-packages"]


def check_pip_installed(item):
    result = pip_show(item)
    if result.returncode != 0:
        raise ValueError("pip show did not find the installed distribution")
    headers = dict(line.split(": ", 1) for line in result.stdout.splitlines() if ": " in line)
    location = Path(headers["Location"]).resolve(strict=True)
    item["installed_version"] = headers["Version"]
    item["version_match"] = item["installed_version"] == item["expected_version"]
    item["install_location"] = str(location)
    item["in_site_packages"] = location in site_package_roots()
    if not (item["version_match"] and item["in_site_packages"]):
        raise ValueError("pip version or installation location check failed")


def check_installed(item, version_attr):
    item["imported"] = False
    distributions = list(metadata.distributions(name=item["distribution"]))
    item["distribution_count"] = len(distributions)
    if len(distributions) != 1:
        raise ValueError("expected one matching installed distribution")
    dist = distributions[0]
    item["installed_version"] = dist.version
    item["version_match"] = dist.version == item["expected_version"]

    module = importlib.import_module(item["module"])
    item["imported"] = True
    module_path = Path(module.__file__).resolve(strict=True)
    item["module_path"] = str(module_path)
    if version_attr == "__component_version__":
        interface_version = getattr(module, "__version__", None)
        item["interface_version"] = None if interface_version is None else str(interface_version)
    if version_attr is not None:
        module_version = getattr(module, version_attr, None)
        item["module_version_field"] = version_attr
        item["module_version"] = None if module_version is None else str(module_version)
        item["version_match"] &= item["module_version"] == item["expected_version"]

    item["in_site_packages"] = any(root in module_path.parents for root in site_package_roots())
    owned = next(
        (entry for entry in dist.files or () if entry.locate().resolve() == module_path),
        None,
    )
    item["owned_by_distribution"] = owned is not None
    item["record_hash_match"] = False
    if owned is not None and owned.hash is not None:
        digest = hashlib.new(owned.hash.mode, module_path.read_bytes()).digest()
        encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        item["record_hash_match"] = encoded == owned.hash.value
    if not all(item[key] for key in (
        "version_match", "in_site_packages", "owned_by_distribution", "record_hash_match"
    )):
        raise ValueError("version or installed-file provenance check failed")


def container_probe(mode):
    checks = []
    for distribution, module, expected, version_attr in PACKAGES:
        item = {"distribution": distribution, "module": module, "expected_version": expected}
        checks.append(item)
        try:
            if mode == "parent":
                check_parent(item)
            elif module is None:
                check_pip_installed(item)
            else:
                check_installed(item, version_attr)
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {exc}"
            break
    passed = len(checks) == len(PACKAGES) and all("error" not in item for item in checks)
    print(RESULT_PREFIX + json.dumps({"overall": "PASS" if passed else "FAIL", "checks": checks}))
    return 0 if passed else 1


def run_container(mode, image_id, source, keep_containers):
    flags = DOCKER_FLAGS if keep_containers else ("--rm", *DOCKER_FLAGS)
    command = [
        "docker", "run", *flags, "-i", "--entrypoint", PYTHON_BIN, image_id, "-", mode,
    ]
    result = subprocess.run(command, input=source, capture_output=True, text=True, check=False)
    payload = {"overall": "FAIL", "checks": []}
    messages = []
    for line in result.stdout.splitlines():
        if line.startswith(RESULT_PREFIX):
            payload = json.loads(line[len(RESULT_PREFIX):])
        else:
            messages.append(line)
    payload.update({"command": command, "rc": result.returncode})
    if messages:
        payload["stdout"] = "\n".join(messages)
    if result.stderr.strip():
        payload["stderr"] = result.stderr.strip()
    return payload


def inspect(image):
    result = subprocess.check_output(["docker", "image", "inspect", image], text=True)
    return json.loads(result)[0]


def run_host(keep_containers):
    import yaml

    script = Path(__file__).resolve()
    evidence = script.parent / "evidence"
    report = {"overall": "FAIL", "recorded_at": datetime.now(timezone.utc).isoformat()}
    try:
        image = yaml.safe_load((script.parent / "image.baseline.yaml").read_text())["image"]
        parent, target = inspect(PARENT_REF), inspect(image["ref"])
        report.update({
            "image": {"ref": image["ref"], "id": target["Id"]},
            "parent_image": {"ref": PARENT_REF, "id": parent["Id"]},
        })
        if parent["Id"] != PARENT_ID or target["Id"] != image["id"]:
            raise ValueError("Docker image IDs differ from the recipe or the generated baseline")
        parent_layers = parent["RootFS"]["Layers"]
        if target["RootFS"]["Layers"][:len(parent_layers)] != parent_layers:
            raise ValueError("target layers do not start with the pinned parent's layers")
        source = script.read_text()
        for mode, image_id in (("parent", parent["Id"]), ("installed", target["Id"])):
            probe = run_container(mode, image_id, source, keep_containers)
            report[mode] = probe
            if probe["rc"] != 0 or probe["overall"] != "PASS":
                break
        else:
            report["overall"] = "PASS"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"

    evidence.mkdir(exist_ok=True)
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", dir=evidence, delete=False) as temp:
        temp.write(output)
    Path(temp.name).replace(evidence / "summary.json")
    print(output, end="")
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("parent", "installed"):
        sys.exit(container_probe(sys.argv[1]))
    if sys.argv[1:] not in ([], ["--keep-containers"]):
        sys.exit("usage: python3 smoke.py [--keep-containers]")
    sys.exit(run_host(keep_containers=len(sys.argv) == 2))
