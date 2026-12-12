#!/usr/bin/env python3
"""Download a pinned BGE-M3 checkpoint under the shared jliu171_data/models mount."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from huggingface_hub import HfApi, snapshot_download


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination', type=Path, default=Path('/mnt/onerec/BAAI/bge-m3'))
    p.add_argument('--revision', default='5617a9f61b028005a4858fdac845db406aefb181')
    a = p.parse_args()
    info = HfApi().model_info('BAAI/bge-m3', revision=a.revision, files_metadata=True)
    files = [f for f in info.siblings if not f.rfilename.startswith(('onnx/', 'imgs/'))
             and (f.rfilename.endswith(('.json', '.model', '.bin', '.pt', '.md')))]
    a.destination.mkdir(parents=True, exist_ok=True)
    print(f'Downloading BAAI/bge-m3 revision={info.sha} to {a.destination}', flush=True)
    snapshot_download('BAAI/bge-m3', revision=info.sha, local_dir=a.destination,
                      allow_patterns=[f.rfilename for f in files], max_workers=4)
    manifest = {'repo_id':'BAAI/bge-m3','revision':info.sha,
                'downloaded_at':datetime.now(timezone.utc).isoformat(),'files':{}}
    for f in files:
        path = a.destination/f.rfilename
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(8*1024**2),b''):digest.update(block)
        expected = (f.lfs.get('sha256') if isinstance(f.lfs,dict) else getattr(f.lfs,'sha256',None))
        if expected and digest.hexdigest() != expected:
            raise RuntimeError(f'Checkpoint checksum mismatch: {f.rfilename}')
        manifest['files'][f.rfilename] = {'sha256':digest.hexdigest(),'size_bytes':path.stat().st_size,
                                         'hub_lfs_sha256':expected}
    (a.destination/'download_manifest.json').write_text(json.dumps(manifest,indent=2))
    print('VERIFIED='+str(a.destination),flush=True)


if __name__ == '__main__':main()
