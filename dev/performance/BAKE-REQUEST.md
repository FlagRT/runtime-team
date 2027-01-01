# `flagperf-inference` 容器启动安装说明（原基座镜像固化清单已撤回）

> **状态变更（2026-12-29，已与基座管理员确认）**：**撤回基座镜像固化申请。** 为避免团队基座镜像体积继续膨胀，且 FlagPerf 并非模型训推运行时的必需组件，后续 FlagPerf（含 `flagperf-inference` wheel 以及 `base/`、`operation/` 基准套件）**均不再固化入团队基座镜像**，改为在**启动容器时按需安装**（或进入容器后离线安装）。
>
> 本文保留原文件名以维持历史与外部引用有效；现行安装入口见下方 §1、§2、§4 与 §5，原镜像固化配方片段作为历史存档保留在 §3（**不再执行**）。
> 制品锁：[`package.lock.json`](package.lock.json) · 构建脚本：[`tools/build_wheel.sh`](tools/build_wheel.sh) · 离线安装冒烟：[`tools/smoke_wheel.py`](tools/smoke_wheel.py) · 实测证据：[`evidence/wheel-smoke-0.3.2.json`](evidence/wheel-smoke-0.3.2.json)（历史 `0.3.1` 记录：[`evidence/wheel-smoke-0.3.1.json`](evidence/wheel-smoke-0.3.1.json)）

## 1. 现行交付口径：容器启动时安装（不固化进基座镜像）

1. **为什么改为容器启动时安装**：
   - 基座镜像仅保留模型训推运行所必需的核心底座与运行时组件（如 `flagos-device-context`、`flagmemory`、`flagrt-framework-adapter`）；
   - FlagPerf 属于按需使用的评测与监控诊断工具，非业务运行必需，且不固化入镜像可避免镜像体积膨胀与跨芯片基座镜像频繁重建。
2. **安装包特征（适合启动期秒级离线安装）**：`flagperf_inference-0.3.2-py3-none-any.whl` 为纯 Python、零强制依赖通用包，体积仅 `788 KiB`（`806,469 B`），`requires-python >= 3.9`，`dependencies = []`，使用 `--no-index --no-deps --no-cache-dir` 安装，不改写镜像内 `torch` / `torch_npu` / `vllm` / `transformers` / `triton` 任何包。
3. **单一包覆盖推理、训练观测与离线报告**：安装后同时提供 `flagprof` CLI（`init` / `run` / `record` / `watch` / `telemetry` / `inspect` / `report` / `delivery`）、`flagprof.training`（含收编后的 `ObservationSession`，外部训练循环无需再手工拷贝 `flagscale_adapter.py` 或配 `PYTHONPATH`）、全部 6 厂商契约与离线报告静态资源。
4. **`base/`、`operation/` 与历史 `training/` 脚本**：同样不入基座镜像，按 [`dev/performance/README.md`](README.md) 从挂载源码目录直接运行。

### 1.1 容器启动时安装方式（推荐）

可直接使用零依赖工具 [`tools/install_in_container.py`](tools/install_in_container.py) 自动按 [`package.lock.json`](package.lock.json) 核验 SHA-256 并完成幂等安装或生成 `compose-override`（离线算力机缓存缺失时自动调用 [`tools/build_wheel.sh`](tools/build_wheel.sh) 从仓根源码构建）：

```bash
# 一键装入运行中的容器（幂等；加 --host 同步装到宿主机，TP2 加 --with-accelerate）
python3 dev/performance/tools/install_in_container.py install --container <容器名>

# 生成不改动锁定 docker-compose.yml 的启动覆盖文件（支持 --mode wheel|repo|both）
python3 dev/performance/tools/install_in_container.py compose-override \
  --service runtime-infer --mode wheel --out /tmp/compose.flagperf.yml
```

如需手工编写或排查，先从 GitHub Release [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2) 下载（或用 [`tools/build_wheel.sh`](tools/build_wheel.sh) 离线构建）并核对 SHA-256（`2da39d995ebb713e9792c1461cf5e5428631fe04d600434f398d7f846a823302`），再在容器启动阶段以只读挂载离线安装：

- **方式 A：`docker compose` 启动命令中幂等安装**（不修改基座镜像；若容器已有 `command` 可拼接在其前面）：
  ```yaml
  volumes:
    - /path/to/wheels:/opt/flagperf-wheels:ro
  command:
    - bash
    - -lc
    - |
      python3 -m pip show flagperf-inference >/dev/null 2>&1 || \
        python3 -m pip install --no-index --no-deps --no-cache-dir \
          /opt/flagperf-wheels/flagperf_inference-0.3.2-py3-none-any.whl
      exec sleep infinity
  ```
- **方式 B：`docker run` / 进入既有运行容器后一次性安装**：
  ```bash
  python3 -m pip install --no-index --no-deps --no-cache-dir \
    /opt/flagperf-wheels/flagperf_inference-0.3.2-py3-none-any.whl
  flagprof --version   # flagprof 0.3.2
  ```
- **与 `dev/lib/up.sh` `env_packages` 的衔接说明**：现行 `dev/lib/baseline.py` 的 `env_packages` 安装器仅支持 `pip install <name>==<version> -i <index_url>`（PEP 503 包索引），暂不支持直接指定本地 wheel 路径或 GitHub Release 直链；因此当前以方式 A / B 执行启动安装，若后续团队建立内部 PyPI 索引或扩展 `baseline.py` 支持离线 wheel，再按 `ENV-SPEC.md` §3.3 登记。

## 2. 发布状态（`FlagRT/FlagPerf` 侧已完成）

`0.3.2`（最新）与 `0.3.1` 源码及可复现制品均已完成合入、打标、公开 Release 上传与下载校验，三方一致（`Tag v0.3.2 git archive → wheel`、`sdist → wheel` 与公开 Release 下载字节 SHA-256 完全一致）：

1. [x] `FlagPerf` `dev-zkm`（`2bd521ff`、`cd721e74`）已通过 [PR #26](https://github.com/FlagRT/FlagPerf/pull/26) 合入 `FlagRT/FlagPerf` `dev-1.0`（合入提交 `40c52e9be5676d42d5cb1bb57bba4b48a88bed0b`）；
2. [x] 已在 `40c52e9b` 上推送注释 Tag `v0.3.2` 并发布稳定版 GitHub Release [`v0.3.2`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.2)（`2026-12-30T15:18:26Z`），上传并校验公开下载的 `flagperf_inference-0.3.2-py3-none-any.whl`（`806,469 B`，SHA-256 `2da39d99…`）与 `flagperf_inference-0.3.2.tar.gz`（`697,547 B`，SHA-256 `28da1ead…`）；固定 `SOURCE_DATE_EPOCH=1798643843` 从 Tag `v0.3.2` 或 Release sdist 重建可复现完全一致的 SHA-256；
3. [x] [`package.lock.json`](package.lock.json) 已锁定为 `commit: "40c52e9be5676d42d5cb1bb57bba4b48a88bed0b"`、`branch: "dev-1.0"`、`tag: "v0.3.2"`、`published: true`、`published_at: "2026-12-30T15:18:26Z"`、`delivery_mode: "container-startup-install"`，供容器启动安装与宿主机离线安装核验（历史 `v0.3.1` 登记在 `historical_releases`）。

## 3. 历史镜像固化配方片段（已撤回，仅供存档，不再执行）

> 以下片段为 2026-12-21 拟议固化入基座镜像时起草的参考内容；2026-12-29 与管理员确认不再固化进基座镜像后已停止执行，仅作历史记录保留。

### 3.1 `assets/wheels.lock` 参考行（历史）

```text
976125978d0c114c210b18537b46d14c3dad5dd92d30fffbdb2c85827286918c flagperf_inference-0.3.1-py3-none-any.whl https://github.com/FlagRT/FlagPerf/releases/download/v0.3.1/flagperf_inference-0.3.1-py3-none-any.whl
```

### 3.2 `Dockerfile.repro` 参考指令（历史）

```dockerfile
COPY assets/wheels/flagperf_inference-0.3.1-py3-none-any.whl /opt/flagrt/runtime-wheels/
RUN "$PYTHON_BIN" -m pip install --no-index --no-deps --no-cache-dir /opt/flagrt/runtime-wheels/flagperf_inference-0.3.1-py3-none-any.whl
```

### 3.3 `smoke.py` 与 `baked_provenance.py` 参考条目（历史）

- `dev/images/<lineage>/v<N>/smoke.py` 的 `PACKAGES`：
  ```python
  ("flagperf-inference", "flagprof", "0.3.1", "__version__"),
  ```
- `baked_provenance.py` 的 `PACKAGES`：
  ```python
  "flagperf-inference": ("flagprof", "__version__"),
  ```

## 4. 伴随纯 Python 依赖说明：`accelerate==1.10.1`（仅多卡 TP2 场景按需安装）

现行昇腾推理 `v2` 与训练 `v4` 镜像已预装 `transformers==5.5.3`，但未装 `accelerate`。在执行 `transformers` 原生 `tp_plan="auto"`（含 F04 双卡 TP2 推理/通信分析及其他多卡 HF 负载）时会因缺少 `accelerate` 报错。

与 `flagperf-inference` 一致，`accelerate` 亦**不要求固化入基座镜像**，仅在运行多卡 TP2 场景时随容器启动按需离线安装（或经环境层按需准备）：

```text
3621cff60b9a27ce798857ece05e2b9f56fcc71631cfb31ccf71f0359c311f11 accelerate-1.10.1-py3-none-any.whl https://files.pythonhosted.org/packages/25/18/f42c44d8f21b42654605568621c51065620c11a8431b5b4e131274e5e151/accelerate-1.10.1-py3-none-any.whl
```

- 体积 `374,909 B`（366 KiB），纯 Python `py3-none-any`，在 `train-v4` 中已于第三批 F04 验证过 `--no-deps` 安装且不覆盖任何基座包。
- `accelerate` 不属于 `flagperf-inference` 强制依赖；不装它不影响单卡 profiling、精度差分、停滞诊断、设备遥测与训练观测。

## 5. 宿主机侧复用说明

同一份 `flagperf_inference-0.3.2-py3-none-any.whl` 也可直接在宿主机（Python ≥ 3.9）离线安装：

```bash
python3 -m pip install --user --no-index --no-deps flagperf_inference-0.3.2-py3-none-any.whl
flagprof --version
```

安装后即可在宿主机直接使用 `flagprof watch`（F05 完整 DCMI 遥测）、`flagprof telemetry check`、`flagprof inspect` 与 `flagprof report`（零卡离线查看/重绘报告），无需手动设置 `PYTHONPATH`。

## 6. 现行基座镜像离线安装冒烟实测摘要

已在现行两套锁定镜像启动的临时容器上以 `--network=none`、无 NPU、零仓挂载、零 `PYTHONPATH`、`PYTHONSAFEPATH=1`、`cwd=/tmp` 完成 `--no-index --no-deps` 安装与兼容性实测（`0.3.2` 完整机器记录见 [`evidence/wheel-smoke-0.3.2.json`](evidence/wheel-smoke-0.3.2.json)），该结果直接验证了“容器启动时安装”形态下的零依赖漂移与组件共存：

| 现行基座镜像 | 父镜像原无此包 | 安装包差集 | `site-packages` + `RECORD` 校验 | 既有三组件共存 | 6 厂商契约 + `ObservationSession` 无 `torch` 导入 | `cpu-demo` 端到端 HTML 报告 | 结果 |
|---|---|---|---|---|---|---|---|
| `ascend-infer-vllm/v2` (`69db39d9…`) | 是 | 仅新增 `flagperf-inference==0.3.2` | 通过（`safe_path=true`，`shadow_paths=[]`） | 通过（`0.4.0` / `0.3.0` / `0.4.0`） | 通过（6/6 契约，`torch_imported=false`） | 通过（`122,323 B`） | **PASS** |
| `ascend-train-comm/v4` (`9d3b597d…`) | 是 | 仅新增 `flagperf-inference==0.3.2` | 通过（`safe_path=true`，`shadow_paths=[]`） | 通过（`0.4.0` / `0.3.0` / `0.4.0`） | 通过（6/6 契约，`torch_imported=false`） | 通过（`122,376 B`） | **PASS** |
