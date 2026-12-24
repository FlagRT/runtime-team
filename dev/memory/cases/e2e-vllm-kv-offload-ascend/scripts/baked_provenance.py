"""固化形态取证：核对本解释器实际加载的固化包来自镜像内 site-packages。

字段与判法照训练腿样例的加载证据（dev/memory/cases/pool-ascend910c 的 lib/pytest_baked.py 与
evidence/imports.json），不另立格式。差别只有两处：核对对象是本镜像的三个固化包（训练环境装配的
cann-shmem 不在本镜像内）；每个阶段多记一个 interpreter（实际解释器）。

用法：由样例的容器侧执行体 import 后调用，不单独运行。
    from baked_provenance import Provenance
    provenance = Provenance(os.environ["FLAGRT_BAKED_VERSIONS"], "<证据目录>/imports.json")
    if not provenance.record("before_collection"):   # 收集前：被测模块导入之前
        sys.exit(1)
    ...  # 导入被测模块
    if not provenance.record("before_tests"):        # 用例执行前
        sys.exit(1)

FLAGRT_BAKED_VERSIONS：JSON 串 {发行包名: 预期版本}，宿主侧取自镜像基线 image.baseline.yaml 的 baked_packages。
两个阶段的结果累加写入同一个 imports.json；任一阶段不通过即整体不通过。
"""
import importlib
from importlib import metadata
import json
from pathlib import Path
import sys
import sysconfig

# 发行包名 → (顶层模块名, 模块上的版本属性；None 表示只核对发行包版本)
PACKAGES = {
    "flagos-device-context": ("runtime", "__component_version__"),
    "flagmemory": ("flagmemory", "__version__"),
    "flagrt-framework-adapter": ("flagrt_adapter", None),
}
STAGES = ("before_collection", "before_tests")


def probe(expected):
    """本进程此刻的加载位置核对。返回值即 imports.json 里一个阶段的记录。"""
    roots = {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}
    paths = [Path(entry or ".").resolve() for entry in sys.path]
    shadow_paths = [
        str(path) for path in paths if path not in roots
        and any((path / module).exists() or (path / f"{module}.py").exists()
                for module, _ in PACKAGES.values())
    ]
    checks = {}
    for name, (module_name, version_attr) in PACKAGES.items():
        check = checks[name] = {"expected_version": expected.get(name), "module": module_name}
        try:
            dist = metadata.distribution(name)
            location = Path(dist.locate_file("")).resolve()
            check.update(version=dist.version, distribution_location=str(location))
            in_site_packages = location in roots
            module = importlib.import_module(module_name)
            module_path = Path(module.__file__).resolve(strict=True)
            check["__file__"] = str(module_path)
            in_site_packages &= location in module_path.parents
            check["owned_by_distribution"] = any(
                entry.locate().resolve() == module_path for entry in dist.files or ())
            version_ok = dist.version == expected[name]
            if version_attr:
                check["module_version"] = getattr(module, version_attr, None)
                version_ok &= check["module_version"] == expected[name]
            check.update(in_site_packages=in_site_packages, version_match=version_ok)
            check["pass"] = in_site_packages and version_ok and check["owned_by_distribution"]
        except Exception as exc:
            check.update({"pass": False, "error": f"{type(exc).__name__}: {exc}"})
    return {
        "cwd": str(Path.cwd()),
        "interpreter": sys.executable,
        "safe_path": sys.flags.safe_path,
        "sys_path": list(sys.path),
        "resolved_sys_path": [str(path) for path in paths],
        "shadow_paths": shadow_paths,
        "packages": checks,
        "pass": sys.flags.safe_path and not shadow_paths and all(item["pass"] for item in checks.values()),
    }


class Provenance:
    def __init__(self, expected, out_path):
        if isinstance(expected, str):
            expected = json.loads(expected)
        self.expected = expected
        self.out_path = Path(out_path)
        try:
            self.stages = json.loads(self.out_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.stages = {}
        if not isinstance(self.stages, dict):
            self.stages = {}

    def record(self, stage):
        result = probe(self.expected)
        self.stages[stage] = result
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self.out_path.write_text(json.dumps(self.stages, indent=2) + "\n", encoding="utf-8")
        for name, check in result["packages"].items():
            location = check.get("__file__") or check.get("distribution_location") or check.get("error")
            print(f"[{'PASS' if check['pass'] else 'FAIL'}] {stage} {name}: {location} "
                  f"version={check.get('version')}", flush=True)
        print(f"[{'PASS' if result['pass'] else 'FAIL'}] {stage}: interpreter={result['interpreter']} "
              f"safe_path={result['safe_path']} shadow_paths={result['shadow_paths']}", flush=True)
        return result["pass"]

    def passed(self):
        return all(isinstance(self.stages.get(stage), dict) and self.stages[stage].get("pass", False)
                   for stage in STAGES)
