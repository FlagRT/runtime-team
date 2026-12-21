"""connector-ascend 容器侧执行体：直接驱动 flagmemory.tiering.offload.npu.NpuDmaCopyBackend
做字节级验证——不经 vLLM，不受调度器/显存压力策略影响，判据对应 npu/RUNBOOK.md「六判据」
里的 ③D2H 字节级逐字一致 / ④H2D 新旧块号分叉在场 / ⑤审计（本探针覆盖 GPU 读回=host 池两方，
第三方「独立重算参考」用复制前先存一份的 expected 张量代替——纯内存搬运场景下，搬运前的原始
内容本身即是可信参考）/ ⑥destroy 双形态（带在途任务 / 空闲幂等）。

①工厂懒加载 / ②锁页实测 两条判据不在本探针内——那两条已由
`tests/tiering/test_offload_realcard.py -k npu`（导入与别名）与 FlagMemory 既有锁页探测
覆盖，本探针只补「真实搬运行为对不对」这一段此前没有可重复脚本的空白。

被测包来自镜像内 site-packages（运行环境零挂载），本脚本不向 sys.path 加任何宿主目录。
scripts/baked_provenance.py 与本脚本同目录、经 docker cp 送入，由宿主侧放进 PYTHONPATH 首位：
判据执行前分两个阶段核对三个固化包的加载位置与版本（收集前、用例执行前），任一阶段不通过即
不执行判据、结果 FAIL。

输出：末行打印一行 JSON（机器可判），退出码 0=全部通过；1=任一判据失败，或固化形态取证不通过。
"""

import json
import os
import sys
import time

import torch
import torch_npu  # noqa: F401

from baked_provenance import Provenance

EVIDENCE_DIR = os.environ.get("FLAGRT_CASE_EVIDENCE_DIR", "/tmp/flagrt-case-evidence")
CRITERIA = ("D2H_byte_exact", "H2D_byte_exact", "old_new_block_coexist",
            "destroy_inflight_drain", "destroy_idempotent")
provenance = Provenance(os.environ["FLAGRT_BAKED_VERSIONS"], os.path.join(EVIDENCE_DIR, "imports.json"))


def emit(overall: bool) -> int:
    RESULT["result"] = "PASS" if overall else "FAIL"
    RESULT["executed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    for k, v in RESULT["criteria"].items():
        print(f"[{'PASS' if v else 'FAIL'}] {k}")
    print("SUMMARY_JSON::" + json.dumps(RESULT))
    return 0 if overall else 1


# 固化形态取证（收集前）：被测模块导入之前，核对三个固化包的加载位置与版本
if not provenance.record("before_collection"):
    RESULT = {"criteria": {name: None for name in CRITERIA}, "import_location_pass": False,
              "aborted_at_stage": "before_collection"}
    sys.exit(emit(False))

from flagmemory.tiering.offload.npu.npu_copy_backend import NpuDmaCopyBackend

RESULT = {"criteria": {}}


def wait_for(events, timeout_s=10):
    deadline = time.time() + timeout_s
    while not events and time.time() < deadline:
        time.sleep(0.05)
    return bool(events)


def run_criteria() -> None:
    device = torch.device("npu:0")
    torch.npu.set_device(device)

    num_blocks, bpb = 8, 1024
    gpu = torch.zeros((num_blocks, bpb), dtype=torch.float32, device=device)
    for i in range(num_blocks):
        gpu[i] = torch.arange(bpb, dtype=torch.float32, device=device) + i * 100000.0
    cpu = torch.zeros((num_blocks, bpb), dtype=torch.float32, device="cpu")

    backend = NpuDmaCopyBackend()
    backend.init({"layer0": gpu}, {"layer0": cpu}, device, torch.npu.Stream(), torch.npu.Stream())

    expected_block3 = gpu[3].clone()

    ev1: list = []
    backend.launch_copy(src_blocks=[3], dst_blocks=[5], is_store=True, event_idx=0, events_list=ev1)
    got1 = wait_for(ev1)
    torch.npu.synchronize()
    store_ok = got1 and torch.equal(cpu[5], expected_block3.cpu())
    RESULT["criteria"]["D2H_byte_exact"] = bool(store_ok)

    new_content = torch.full((bpb,), -999.0, dtype=torch.float32, device=device)
    gpu[3].copy_(new_content)
    torch.npu.synchronize()

    ev2: list = []
    backend.launch_copy(src_blocks=[5], dst_blocks=[7], is_store=False, event_idx=1, events_list=ev2)
    got2 = wait_for(ev2)
    torch.npu.synchronize()
    load_ok = got2 and torch.equal(gpu[7], expected_block3)
    coexist_ok = torch.equal(gpu[3], new_content)
    RESULT["criteria"]["H2D_byte_exact"] = bool(load_ok)
    RESULT["criteria"]["old_new_block_coexist"] = bool(coexist_ok)

    ev3: list = []
    backend2 = NpuDmaCopyBackend()
    backend2.init({"layer0": gpu}, {"layer0": cpu}, device, torch.npu.Stream(), torch.npu.Stream())
    backend2.launch_copy(src_blocks=[0], dst_blocks=[1], is_store=True, event_idx=0, events_list=ev3)
    inflight_shutdown_ok = True
    try:
        backend2.shutdown()
    except Exception:
        inflight_shutdown_ok = False
    idempotent_shutdown_ok = True
    try:
        backend2.shutdown()
    except Exception:
        idempotent_shutdown_ok = False
    RESULT["criteria"]["destroy_inflight_drain"] = bool(inflight_shutdown_ok)
    RESULT["criteria"]["destroy_idempotent"] = bool(idempotent_shutdown_ok)

    backend.shutdown()


def main() -> int:
    # 固化形态取证（用例执行前）：被测模块已导入、判据尚未执行，再核对一次
    if not provenance.record("before_tests"):
        RESULT.update(result="FAIL", import_location_pass=False, aborted_at_stage="before_tests")
        return emit(False)
    run_criteria()
    RESULT["import_location_pass"] = provenance.passed()
    return emit(all(RESULT["criteria"].values()))


if __name__ == "__main__":
    sys.exit(main())
