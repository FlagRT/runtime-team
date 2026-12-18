"""Run the component suite and record the installed packages used by pytest."""

from base64 import urlsafe_b64encode
import hashlib
import importlib
from importlib import metadata
import json
from pathlib import Path
import sys
import sysconfig

PACKAGES = {
    "flagmemory": ("flagmemory", "__version__"),
    "flagos-device-context": ("runtime", "__component_version__"),
    "flagrt-framework-adapter": ("flagrt_adapter", None),
    "cann-shmem": (None, None),
}


def check_shmem_record(dist, location):
    # Discover the package without initializing its device-dependent runtime.
    spec = importlib.util.find_spec("shmem")
    module = Path(spec.origin).resolve(strict=True) if spec and spec.origin else None
    package_root = location / "shmem"
    verified = 0
    mismatches = []
    owns_module = False
    for entry in dist.files or ():
        if entry.parts[0] != "shmem" or entry.hash is None:
            continue
        path = Path(dist.locate_file(entry)).resolve()
        owns_module |= path == module
        if package_root in path.parents and path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, entry.hash.mode).digest()
            actual = urlsafe_b64encode(digest).decode("ascii").rstrip("=")
            if actual == entry.hash.value and path.stat().st_size == entry.size:
                verified += 1
                continue
        mismatches.append(str(entry))
    return {
        "module_candidate": str(module) if module else None,
        "record_files_verified": verified,
        "record_mismatches": mismatches,
        "record_match": owns_module and verified > 0 and not mismatches,
    }


def probe(expected):
    roots = {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}
    paths = [Path(entry or ".").resolve() for entry in sys.path]
    shadow_paths = [
        str(path) for path in paths if path not in roots
        and ((path / "flagmemory").exists() or (path / "flagmemory.py").exists())
    ]
    checks = {}
    for name, (module_name, version_attr) in PACKAGES.items():
        check = checks[name] = {"expected_version": expected[name], "module": module_name}
        try:
            dist = metadata.distribution(name)
            location = Path(dist.locate_file("")).resolve()
            check.update(version=dist.version, distribution_location=str(location))
            in_site_packages = location in roots
            if module_name:
                module = importlib.import_module(module_name)
                module_path = Path(module.__file__).resolve(strict=True)
                check["__file__"] = str(module_path)
                in_site_packages &= location in module_path.parents
                check["owned_by_distribution"] = any(
                    entry.locate().resolve() == module_path for entry in dist.files or ()
                )
            if name == "cann-shmem":
                check.update(check_shmem_record(dist, location))
            version_ok = dist.version == expected[name]
            if version_attr:
                check["module_version"] = getattr(module, version_attr, None)
                version_ok &= check["module_version"] == expected[name]
                if name == "flagmemory":
                    # 池冒烟的既有版本判据。
                    version_ok &= check["module_version"] == "0.3.0"
            check.update(in_site_packages=in_site_packages, version_match=version_ok)
            check["pass"] = (
                in_site_packages and version_ok and check.get("owned_by_distribution", True)
                and check.get("record_match", True)
            )
        except Exception as exc:
            check.update({"pass": False, "error": f"{type(exc).__name__}: {exc}"})
    return {
        "cwd": str(Path.cwd()),
        "safe_path": sys.flags.safe_path,
        "sys_path": list(sys.path),
        "resolved_sys_path": [str(path) for path in paths],
        "shadow_paths": shadow_paths,
        "packages": checks,
        "pass": sys.flags.safe_path and not shadow_paths and all(item["pass"] for item in checks.values()),
    }


def main():
    out = Path(sys.argv.pop(1))
    expected = json.loads(sys.argv.pop(1))
    stages = {}

    def record(stage):
        stages[stage] = probe(expected)
        out.write_text(json.dumps(stages, indent=2) + "\n", encoding="utf-8")
        for name, check in stages[stage]["packages"].items():
            state = "PASS" if check["pass"] else "FAIL"
            location = check.get("__file__") or check.get("module_candidate") or check.get("distribution_location")
            detail = f" RECORD files verified={check['record_files_verified']}" if "record_files_verified" in check else ""
            print(f"[{state}] {stage} {name}: {location} version={check.get('version')}{detail}", flush=True)
        return stages[stage]["pass"]

    # 保持套件的 torch.cuda 兼容入口。pytest 与加载断言使用同一解释器。
    import torch_npu.contrib.transfer_to_npu  # noqa: F401
    import pytest

    if not record("before_collection"):
        return 1

    class CheckCollectedPaths:
        def pytest_collection_finish(self, session):
            # 收集后核对搜索路径与 pytest 进程缓存的模块。
            if not record("before_tests"):
                pytest.exit("baked package provenance check failed", returncode=1)

        def pytest_sessionfinish(self, session, exitstatus):
            # Verify the Python entry point after the pool tests so shmem's
            # import-time checks and sys.path changes cannot affect them.
            if exitstatus != 0:
                return
            try:
                module = importlib.import_module("shmem")
                location = str(Path(module.__file__).resolve(strict=True))
                evidence = {
                    "__file__": location,
                    "native_loaded": vars(module).get("_NATIVE_LOADED"),
                    "matches_record": location == stages["before_tests"]["packages"]["cann-shmem"]["module_candidate"],
                }
            except Exception as exc:
                evidence = {"error": f"{type(exc).__name__}: {exc}"}
            stages["shmem_after_tests"] = evidence
            out.write_text(json.dumps(stages, indent=2) + "\n", encoding="utf-8")
            print(f"[INFO] cann-shmem after tests: {json.dumps(evidence)}", flush=True)

    return pytest.main(sys.argv[1:], plugins=[CheckCollectedPaths()])


if __name__ == "__main__":
    sys.exit(main())
