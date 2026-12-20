"""External PEP-420 MetaPathFinder so FlagPerf/operation/runtime is not shadowed by site-packages/runtime."""
import importlib.abc
import importlib.machinery
import os
from pathlib import Path
import sys


class _FlagPerfOperationRuntimeFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname != 'runtime' or path is not None:
            return None
        candidates = []
        argv0 = sys.argv[0] if sys.argv else ''
        if argv0 and argv0 not in ('-c', '-m'):
            script_path = Path(argv0).resolve()
            candidates.extend([script_path.parent / 'runtime', script_path.parent.parent / 'runtime'])
        cwd = Path.cwd().resolve()
        candidates.extend([cwd / 'runtime', cwd / 'operation' / 'runtime'])
        env_root = os.environ.get('FLAGPERF_OP_ROOT')
        if env_root:
            candidates.append(Path(env_root) / 'runtime')
        for cand in candidates:
            if (cand / 'cli.py').is_file() and (cand / 'evidence.py').is_file():
                spec = importlib.machinery.ModuleSpec('runtime', loader=None, is_package=True)
                spec.submodule_search_locations = [str(cand)]
                return spec
        return None


if os.environ.get('FLAGPERF_RESOLVE_OP_RUNTIME') == '1':
    sys.meta_path.insert(0, _FlagPerfOperationRuntimeFinder())
