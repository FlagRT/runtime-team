"""Sequential two-card qualification in an already isolated training container.

The input manifest contains paths relative to --inputs. Never downloads data
or claims a missing case passed. An outer deadline covers launcher and workers.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys


TABULAR = {"ple", "esmm", "dlrm"}
MODELS = ("esmm", "dlrm", "ple", "onerec", "qwen-text", "qwen-vl")
ROUTES = {"ascend":("flagcx","hccl"), "ppu":("nccl",), "kunlun":("flagcx",)}


def bounded(cmd, limit):
    with subprocess.Popen(cmd, start_new_session=True) as proc:
        try:
            return proc.wait(timeout=limit)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--platform",choices=ROUTES,required=True)
    p.add_argument("--collective",required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--inputs",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--runtime-root",type=Path,required=True)
    p.add_argument("--timeout",type=int,default=300)
    p.add_argument("--only",nargs="+",choices=MODELS,default=MODELS)
    p.add_argument("--check-only",action="store_true")
    a=p.parse_args()
    if a.collective not in ROUTES[a.platform] or a.timeout<1 or len(set(a.only))!=len(a.only):
        p.error("invalid backend, timeout or duplicate case")
    manifest=json.loads(a.manifest.read_text())
    a.output.mkdir(parents=True,exist_ok=False)
    results={}
    for model in a.only:
        row=manifest[model]
        data=a.inputs/row["data"]
        weights=None if model in TABULAR else a.inputs/row["weights"]
        if not data.is_file() or (weights is not None and not (weights/"config.json").is_file()):
            results[model]={"status":"MISSING_INPUT"}
            continue
        if a.check_only:
            results[model]={"status":"INPUT_PRESENT_NOT_TESTED"}
            continue
        script=Path(__file__).parent/("run_tabular_case.py" if model in TABULAR else "run_checkpoint_pair.py")
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=s.getsockname()[1]
        out=a.output/model
        cmd=[sys.executable,"-m","torch.distributed.run","--nproc-per-node=2","--master-addr=127.0.0.1",
             f"--master-port={port}",str(script),"run","--model",model,"--platform",a.platform,
             "--collective",a.collective,"--steps",str(50 if weights is None else 4),"--data",str(data),
             "--runtime-root",str(a.runtime_root),"--out",str(out)]
        if weights is not None:
            cmd.extend(["--weights",str(weights)])
        try:
            code=bounded(cmd,a.timeout)
            if code==0:
                code=bounded([sys.executable,str(script),"verify","--out",str(out)],a.timeout)
            results[model]={"status":"PASS" if code==0 else "FAIL","exit":code}
        except subprocess.TimeoutExpired:
            results[model]={"status":"TIMEOUT"}
        if results[model]["status"] != "PASS":
            break  # Do not submit another model on a possibly bad device group.
    for model in a.only:
        results.setdefault(model,{"status":"NOT_RUN_AFTER_FAILURE"})
    (a.output/"suite.json").write_text(json.dumps({"platform":a.platform,"backend":a.collective,
                                                  "cases":results},indent=2)+"\n")
    expected="INPUT_PRESENT_NOT_TESTED" if a.check_only else "PASS"
    return int(any(v["status"]!=expected for v in results.values()))


if __name__=="__main__":
    raise SystemExit(main())
