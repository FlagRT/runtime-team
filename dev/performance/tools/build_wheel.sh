#!/usr/bin/env bash
# Deterministic, offline builder for flagperf-inference sdist & wheel + sdist->wheel reproducibility check.
# Usage:
#   bash dev/performance/tools/build_wheel.sh [--repo PATH] [--ref GIT_REF] [--out DIR] [--image REF] [--python-bin PATH]
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
REPO="$ROOT/FlagPerf"
REF="HEAD"
OUT="/tmp/flagperf-dist"
IMAGE="flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64"
PYTHON_BIN="/usr/local/python3.11.15/bin/python3"

while (( $# > 0 )); do
  case "$1" in
    --repo) REPO="$2"; shift 2 ;;
    --ref) REF="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --image) IMAGE="$2"; shift 2 ;;
    --python-bin) PYTHON_BIN="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

COMMIT="$(git -C "$REPO" rev-parse "${REF}^{commit}")"
EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$REPO" show -s --format=%ct "$COMMIT")}"
WORK="$(mktemp -d /tmp/flagperf-wheel-build-XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

umask 0022
mkdir -p "$WORK/src" "$WORK/out" "$OUT"
git -C "$REPO" archive "$COMMIT" inference LICENSE.md | tar -xf - -C "$WORK/src"
# Normalize file modes and timestamps to SOURCE_DATE_EPOCH for bit-reproducible sdist & wheel.
find "$WORK/src" -type d -exec chmod 0755 {} +
find "$WORK/src" -type f -exec chmod 0644 {} +
find "$WORK/src" -exec touch -h -d "@$EPOCH" {} +

docker run -i --rm --network=none --pull=never --runtime=runc \
  --user "$(id -u):$(id -g)" \
  --env "HOME=/tmp" \
  --env "SOURCE_DATE_EPOCH=$EPOCH" \
  --env "TORCH_DEVICE_BACKEND_AUTOLOAD=0" \
  --env "PYTHONDONTWRITEBYTECODE=1" \
  --volume "$WORK:/work:rw" \
  --entrypoint "$PYTHON_BIN" \
  "$IMAGE" - "$COMMIT" "$EPOCH" <<'PY'
from datetime import datetime, timezone
import gzip
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import zipfile

from setuptools import build_meta

commit = sys.argv[1]
epoch = int(sys.argv[2])
src = Path("/work/src/inference")
sdist_src = Path("/work/sdist_src/inference")
out = Path("/work/out")
direct_dir = Path("/work/direct")
rebuilt1_dir = Path("/work/rebuilt1")
rebuilt2_dir = Path("/work/rebuilt2")
for d in (direct_dir, rebuilt1_dir, rebuilt2_dir):
    d.mkdir(parents=True, exist_ok=True)
shutil.copytree(src, sdist_src)
for p in [sdist_src, *sdist_src.rglob("*")]:
    os.utime(p, (epoch, epoch))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# 1. Build sdist from a clean archived copy of inference/
cwd = os.getcwd()
os.chdir(sdist_src)
try:
    sdist_name = build_meta.build_sdist(str(out))
finally:
    os.chdir(cwd)
sdist_path = out / sdist_name

# Normalize sdist tar timestamps & gzip mtime to SOURCE_DATE_EPOCH for reproducibility
repacked_sdist = out / (sdist_name + ".norm")
with tarfile.open(sdist_path, "r:gz") as tin:
    members = sorted(tin.getmembers(), key=lambda m: m.name)
    with repacked_sdist.open("wb") as raw_out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, mtime=epoch) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tout:
                for member in members:
                    data = tin.extractfile(member) if member.isfile() else None
                    info = tarfile.TarInfo(name=member.name)
                    info.size = member.size
                    info.mode = member.mode
                    info.mtime = epoch
                    info.type = member.type
                    info.linkname = member.linkname
                    info.uid = 0
                    info.gid = 0
                    info.uname = ""
                    info.gname = ""
                    tout.addfile(info, data)
repacked_sdist.replace(sdist_path)

# 2. Build canonical wheel from sdist twice in separate isolated dirs
for target_dir in (rebuilt1_dir, rebuilt2_dir):
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
         "--no-build-isolation", "--no-cache-dir", "--wheel-dir", str(target_dir), str(sdist_path)],
        check=True,
    )
# 3. Also build directly from clean inference/ source tree to cross-check
subprocess.run(
    [sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps",
     "--no-build-isolation", "--no-cache-dir", "--wheel-dir", str(direct_dir), str(src)],
    check=True,
)

whl1, = list(rebuilt1_dir.glob("*.whl"))
whl2, = list(rebuilt2_dir.glob("*.whl"))
direct_whl, = list(direct_dir.glob("*.whl"))

sha1 = sha256_file(whl1)
sha2 = sha256_file(whl2)
direct_sha = sha256_file(direct_whl)
if whl1.name != whl2.name or sha1 != sha2:
    raise RuntimeError(f"sdist->wheel not reproducible: {sha1} != {sha2}")

if direct_sha != sha1:
    with zipfile.ZipFile(whl1) as z1, zipfile.ZipFile(direct_whl) as z2:
        diffs = []
        for n in sorted(set(z1.namelist()) | set(z2.namelist())):
            if n not in z1.namelist() or n not in z2.namelist():
                diffs.append(f"presence:{n}")
            elif z1.read(n) != z2.read(n):
                diffs.append(f"content:{n}")
            elif z1.getinfo(n).date_time != z2.getinfo(n).date_time or z1.getinfo(n).external_attr != z2.getinfo(n).external_attr:
                diffs.append(f"meta:{n}:{z1.getinfo(n).date_time}/{oct(z1.getinfo(n).external_attr)} vs {z2.getinfo(n).date_time}/{oct(z2.getinfo(n).external_attr)}")
        print("NOTE direct-vs-sdist wheel zip diffs:", diffs[:10], file=sys.stderr)

final_whl = out / whl1.name
shutil.copyfile(whl1, final_whl)

manifest = {
    "commit": commit,
    "source_date_epoch": epoch,
    "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "python": ".".join(map(str, sys.version_info[:3])),
    "pip": metadata.version("pip"),
    "setuptools": metadata.version("setuptools"),
    "wheel": metadata.version("wheel"),
    "wheel_artifact": {
        "filename": final_whl.name,
        "size_bytes": final_whl.stat().st_size,
        "sha256": sha1,
    },
    "sdist_artifact": {
        "filename": sdist_path.name,
        "size_bytes": sdist_path.stat().st_size,
        "sha256": sha256_file(sdist_path),
    },
    "rebuild_matches_wheel": True,
    "direct_source_matches_wheel": direct_sha == sha1,
}
(out / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps(manifest, indent=2))
PY

cp "$WORK/out/"* "$OUT/"
echo "Artifacts copied to $OUT"
