"""Run the component suite and record the installed packages used by pytest."""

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
            version_ok = dist.version == expected[name]
            if version_attr:
                check["module_version"] = getattr(module, version_attr, None)
                version_ok &= check["module_version"] == expected[name]
                if name == "flagmemory":
                    # 池冒烟的既有版本判据。
                    version_ok &= check["module_version"] == "0.3.0"
            check.update(in_site_packages=in_site_packages, version_match=version_ok)
            check["pass"] = in_site_packages and version_ok and check.get("owned_by_distribution", True)
        except Exception as exc:
            check.update({"pass": False, "error": f"{type(exc).__name__}: {exc}"})
    return {
        "cwd": str(Path.cwd()),
        "sys_path": list(sys.path),
        "resolved_sys_path": [str(path) for path in paths],
        "shadow_paths": shadow_paths,
        "packages": checks,
        "pass": not shadow_paths and all(item["pass"] for item in checks.values()),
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
            print(f"[{state}] {stage} {name}: {check.get('__file__', check.get('distribution_location'))} "
                  f"version={check.get('version')}", flush=True)
        return stages[stage]["pass"]

    # 保持套件的 torch.cuda 兼容入口。pytest 与加载断言使用同一解释器。
    import torch_npu.contrib.transfer_to_npu  # noqa: F401
    import pytest

    if not record("before_collection"):
        return 1

    class CheckCollectedPaths:
        def pytest_collection_finish(self, session):
            # 上游 conftest 会加入测试树上一级，pytest 会加入测试模块目录。
            # 用例执行前再次核对这些路径与实际缓存的模块。
            if not record("before_tests"):
                pytest.exit("baked package provenance check failed", returncode=1)

    return pytest.main(sys.argv[1:], plugins=[CheckCollectedPaths()])


if __name__ == "__main__":
    sys.exit(main())
