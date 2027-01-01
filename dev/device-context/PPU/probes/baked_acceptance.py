"""Record baked package origins in the process running a PPU offline check."""

from importlib import import_module, metadata, util
from importlib.machinery import PathFinder
import json
import os
from pathlib import Path
import runpy
import sys
import sysconfig

import yaml

MODULES = {
    "flagos-device-context": "runtime",
    "flagmemory": "flagmemory",
    "flagrt-framework-adapter": "flagrt_adapter",
    "vllm-plugin-fl": "vllm_fl",
}


def required_packages(baseline):
    data = yaml.safe_load(baseline.read_text(encoding="utf-8"))
    wheels, repos = data["baked_packages"], data["baked_repos"]
    if not isinstance(wheels, list) or not wheels or not isinstance(repos, dict):
        raise ValueError("invalid baked_packages or baked_repos")
    names = [item["name"] for item in wheels]
    for repo, source in repos.items():
        if repo.lower().startswith("vllm-plugin-"):
            if not source["commit"] or source["commit"] == "unavailable":
                raise ValueError(f"missing source commit for {repo}")
            names.append(repo.lower())
    return {name: MODULES[name] for name in names}


def record(stage, evidence, output, prototype, required, *, load=False):
    site = Path(sysconfig.get_path("purelib")).resolve()
    shadow_paths = sorted({
        str(path) for entry in sys.path
        if (path := Path(entry or ".").resolve()) != site
        and (path.is_relative_to(prototype) or any(
            PathFinder.find_spec(name, [entry]) is not None for name in required.values()
        ))
    })
    packages = {}
    for name, module_name in required.items():
        item = packages[name] = {"module": module_name}
        try:
            dist = metadata.distribution(name)
            spec = util.find_spec(module_name)
            origin = Path(spec.origin).resolve(strict=True)
            item.update(distribution=dist.metadata["Name"], version=dist.version,
                        distribution_location=str(Path(dist.locate_file("")).resolve()),
                        origin=str(origin))
            owned_files = dist.files or ()
            if (item["distribution_location"] != str(site)
                    or not origin.is_relative_to(site / module_name)
                    or origin.relative_to(site) not in owned_files):
                raise RuntimeError("module must resolve to an installed file owned by the distribution")
            if load:
                import_module(module_name)
            if module_name in sys.modules:
                module = sys.modules[module_name]
                loaded = Path(module.__file__).resolve(strict=True)
                locations = [Path(entry).resolve(strict=True) for entry in module.__path__]
                item.update(loaded_file=str(loaded), package_paths=[str(path) for path in locations])
                if loaded != origin or locations != [site / module_name]:
                    raise RuntimeError("loaded module differs from the installed package")
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {exc}"
    runtime_modules = {
        name: str(Path(module.__file__).resolve())
        for name, module in sys.modules.items()
        if name.startswith("runtime.") and getattr(module, "__file__", None)
    }
    passed = (
        sys.flags.safe_path and not shadow_paths
        and all("error" not in item and (stage == "before_import" or "loaded_file" in item)
                for item in packages.values())
        and all(Path(path).is_relative_to(site / "runtime") for path in runtime_modules.values())
    )
    evidence[stage] = {
        "pid": os.getpid(),
        "interpreter": sys.executable,
        "cwd": str(Path.cwd()),
        "prototype": str(prototype),
        "safe_path": sys.flags.safe_path,
        "sys_path": list(sys.path),
        "shadow_paths": shadow_paths,
        "site_packages": str(site),
        "packages": packages,
        "runtime_modules": runtime_modules,
        "passed": passed,
    }
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if not passed:
        raise SystemExit(f"baked package isolation assertion failed at {stage}: {output}")
    print(f"baked package isolation verified at {stage}: {output}", flush=True)


def main():
    output = Path(sys.argv[1])
    required = required_packages(Path(sys.argv[2]))
    checker_args = sys.argv[3:]
    evidence = {}
    prototype = Path(__file__).resolve().parents[2] / "prototype"
    record("before_import", evidence, output, prototype, required)
    record("before_checks", evidence, output, prototype, required, load=True)
    if checker_args:
        checker = prototype / "scripts/backend_offline_check.py"
        sys.argv = [str(checker), *checker_args]
        try:
            runpy.run_path(str(checker), run_name="__main__")
        finally:
            record("after_checks", evidence, output, prototype, required)


if __name__ == "__main__":
    main()
