# env/v0 —— 昆仑芯推理腿首发正式运行环境

- **是什么**：`kunlun-infer-vllm v2` 镜像的首发运行环境目录（镜像基线的 `image.env_current` 指向
  本目录）。定位 = 推理腿的**结论性验证与验收运行环境**：vLLM 服务化与 KV connector 宿主栈。
- **本目录 = 一套完备运行环境**：[`docker-compose.yml`](docker-compose.yml)（启动与装配，按
  `dev/ENV-SPEC.md` §3.2 显式从头撰写，不以 compose extends / include 继承任何既有环境）+
  `env.baseline.yaml`（由 `dev/lib/baseline.py export` 生成的版本事实，不手工编辑）+ 本文件。
- **版本事实**：本目录 `env.baseline.yaml`；镜像事实承自 [`../../image.baseline.yaml`](../../image.baseline.yaml)。
- **挂载口径**：**零组件仓挂载**。三个运行时组件与那一行插件修复都已固化进镜像，挂任何同名源树即
  构成源码遮蔽（`dev/ENV-SPEC.md` §2.1、§3.3 规则 1）。宿主模型目录只读挂入，属宿主数据目录、
  不在挂载声明口径内。**尤其勿把仓根或任何目录挂到 `/workspace`** —— 那会把镜像自带、已打补丁的
  插件树整个遮蔽掉，修复随之失效（详见 compose 文件头）。
- **环境层包**：`env_packages: []`（固化后再挂层包会撞 §3.3 规则 1）。
- **设备**：显式声明全部 8 张卡的设备节点与 `/dev/xpuctrl`（daemon 无 default runtime、无容器
  toolkit），容器内逻辑号 == 宿主物理号；实际用卡由 `CUDA_VISIBLE_DEVICES` 自律授予。
- **网络**：`network_mode: none`（生产隔离）。单机服务与集合通信绑回环，三个回环变量钉在
  compose 的 `environment` 里，不靠调用方 `export`（vLLM 的 EngineCore 走 spawn 子进程，
  进程内设置不被子进程继承）。
- **容器命令形态**：镜像 `Entrypoint=["/bin/bash"]` 且不带 `-c`，本目录的 `command` 以 `-c` 开头；
  自己起临时容器时同理，或显式覆盖 entrypoint。
- **目标解释器**：`/root/miniconda/envs/python310_torch29_cuda/bin/python`（容器内 `python` 落
  miniconda base，PATH 不含 conda env bin，跑负载一律用该绝对路径）。

## 用法

```bash
# 仓根执行
docker ps; xpu-smi | head -45          # 共享机礼貌 + 挑 0% 利用率 / 0MiB 显存的空闲卡
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh \
  dev/images/kunlun-infer-vllm/v2/env/v0 --strict
docker exec -it flagrt-kunlun-infer-v2-env-v0-p800 bash
# 收尾（确认自己的进程已结束，不操作他人容器）
FLAGRT_MODELS_DIR=<宿主模型目录> docker compose \
  -f dev/images/kunlun-infer-vllm/v2/env/v0/docker-compose.yml down
```

## 验收期需要协作仓根时

用同一目录的 overlay 文件追加挂载（`docker compose -f docker-compose.yml -f <overlay>.yml`），
**不改本目录的正式装配文件、也不另建第二套环境目录**。正式环境本身永远不声明协作仓根挂载。

## 现状

- 环境本体验证（三步基线 + `up.sh --strict` 装前装后两轮）2026-12-27 在 P800-C 全绿，全部 rc=0；
  原始日志见 [`../../evidence/`](../../evidence/)。
- 真卡全量验收已完成（原始读数见 [`../../evidence/baked-20261227/`](../../evidence/baked-20261227/)）：
  KV 卸载五判据固化前后各 5/5 通过、池化修复功能级双向实证成立（本镜像未复现、父镜像复现）、
  真实 vLLM 服务端到端六段全部通过。四项读数落在三张不同物理卡上（设备节点名与监控索引不是
  同一套编号），按「同机不同卡」理解，定性见现行昆仑芯锁定声明限制条目 `K-14`。
- 正式发版时本目录冻结，后续修订使用新的环境目录。

<!-- changelog
2026-12-28  「现状」节按实际改写：真卡全量验收三项已完成（原写「尚未进行」），并注明四项读数为跨卡
            对照（设备节点名 ≠ xpu-smi 监控索引，映射见 dev/images/TODO.md 待办 #26）。
2026-12-27  新建：推理腿首个正式运行环境（此前本血统只有 v1 的登记式基线与 v1/env/v1）。
            零组件仓挂载、八卡+控制节点映射、模型目录只读、network none + 回环变量钉入、
            环境层包为空；三步基线与严格启动真机全绿。
-->
