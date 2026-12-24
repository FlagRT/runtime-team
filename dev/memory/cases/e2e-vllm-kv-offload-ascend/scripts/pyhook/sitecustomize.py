"""e2e-vllm-kv-offload-ascend 取证钩子（样例自带，不属于被测对象；不改 FlagMemory / vLLM 任何文件）。

作用：给 `flagmemory` 这棵 logger 树挂一个 stderr handler、级别 INFO。Python 启动时由 site 机制自动
import 本文件（launch_in_container.sh 把本目录放进 PYTHONPATH），vllm serve 的 APIServer 与 EngineCore
两个进程都会经过。

为什么需要：FlagMemory connector（flagmemory/tiering/offload/npu/*.py）用的是
`vllm.logger.init_logger(__name__)`，得到的是 `flagmemory.*` logger。vLLM 只给 `vllm.*` 那棵日志树
配 handler（根 logger 无 handler、级别 WARNING），所以 connector 的 logger.info 在真实 vllm serve 下
一行也发不出来——RUNBOOK §4 检查点 1/2 的两行
（`NpuSimpleCPUOffloadWorker: N unique GPU KV tensors, allocating M CPU blocks`、
`NpuSimpleCPUOffloadWorker: host memory mode: …`）默认不会出现在服务日志里。
2026-12-10 在 910c-11 真机实测，并在同一镜像的无卡容器里复核（同一进程内 vllm.* 的 INFO 可见、
flagmemory.* 的不可见；挂上本钩子后可见），见 REPORT。

只动 `flagmemory` 这棵树：其他第三方 logger 不受影响，服务日志不会因此变多。
本钩子只影响日志可见性，不改 connector 的任何执行路径。关闭方式：E2E_CONNECTOR_LOG_HOOK=0
（= 真实默认行为，此时检查点 1/2 的两行不会出现）。
"""
import logging
import sys

try:
    _flagmemory = logging.getLogger("flagmemory")
    if not _flagmemory.handlers:
        _handler = logging.StreamHandler(sys.stderr)
        _handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [flagmemory:%(name)s:%(lineno)d] %(message)s"))
        _flagmemory.addHandler(_handler)
    _flagmemory.setLevel(logging.INFO)
except Exception:  # sitecustomize 里抛异常会让解释器起不来；钩子失败就退回默认行为（日志不可见）
    pass
