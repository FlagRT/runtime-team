"""Record where the baked runtime components are loaded from, in the very process that
runs the env/v0 self-check, and refuse to continue if they do not come from the image.

Usage (inside the container, through verify-env.sh):

    <target python> baked_origins.py <imports.json> [<checker script> [args…]]

Three collection points are recorded: before any of the three modules is imported,
after importing them and before the checker runs, and after the checker returns. At
every point the same facts are asserted: the distribution is installed in the image's
site-packages, the top-level module resolves to a file that distribution owns, no
search path entry outside site-packages holds a same-named top-level module, and the
user site directory is off.

The target interpreter is Python 3.10, which has no safe path flag (3.11 and later
only). The flag is recorded as it reads, together with whether the interpreter
supports it at all, and the equivalent measure is asserted in-process instead: the
user site directory is off (-s), the working directory is not on the search path, and
PYTHONPATH carries only the activation entries of this environment, none of which
holds a top-level module of a baked component.
"""

from importlib import import_module, metadata, util
from importlib.machinery import PathFinder
import json
import os
from pathlib import Path
import runpy
import sys
import sysconfig

PACKAGES = {
    "flagos-device-context": "runtime",
    "flagmemory": "flagmemory",
    "flagrt-framework-adapter": "flagrt_adapter",
}


def record(stage, evidence, output, *, load=False):
    site = Path(sysconfig.get_path("purelib")).resolve()
    shadow_paths = sorted({
        str(path) for entry in sys.path
        if (path := Path(entry or ".").resolve()) != site
        and any(PathFinder.find_spec(name, [entry]) is not None for name in PACKAGES.values())
    })
    packages = {}
    for name, module_name in PACKAGES.items():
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
    cwd_on_sys_path = any(
        entry in ("", ".") or Path(entry).resolve() == Path.cwd() for entry in sys.path)
    safe_path = bool(getattr(sys.flags, "safe_path", 0))
    safe_path_supported = hasattr(sys.flags, "safe_path")
    search_path_guarded = (
        (safe_path if safe_path_supported else bool(sys.flags.no_user_site))
        and not cwd_on_sys_path and not shadow_paths
    )
    passed = (
        search_path_guarded
        and all("error" not in item and (stage == "before_import" or "loaded_file" in item)
                for item in packages.values())
    )
    evidence[stage] = {
        "pid": os.getpid(),
        "interpreter": sys.executable,
        "python_version": sys.version.split()[0],
        "cwd": str(Path.cwd()),
        "safe_path": safe_path,
        "safe_path_supported": safe_path_supported,
        "no_user_site": bool(sys.flags.no_user_site),
        "isolated": bool(sys.flags.isolated),
        "cwd_on_sys_path": cwd_on_sys_path,
        "pythonpath": os.environ.get("PYTHONPATH"),
        "pythonsafepath": os.environ.get("PYTHONSAFEPATH"),
        "search_path_guarded": search_path_guarded,
        "sys_path": list(sys.path),
        "shadow_paths": shadow_paths,
        "site_packages": str(site),
        "packages": packages,
        "passed": passed,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if not passed:
        raise SystemExit(f"baked package isolation assertion failed at {stage}: {output}")
    print(f"baked package isolation verified at {stage}: {output}", flush=True)


def main():
    output = Path(sys.argv[1]).resolve()
    checker_args = sys.argv[2:]
    evidence = {}
    record("before_import", evidence, output)
    record("before_checks", evidence, output, load=True)
    if checker_args:
        checker = Path(checker_args[0]).resolve()
        sys.argv = [str(checker), *checker_args[1:]]
        try:
            runpy.run_path(str(checker), run_name="__main__")
        finally:
            record("after_checks", evidence, output)


if __name__ == "__main__":
    main()
