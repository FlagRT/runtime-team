# `flagperf-inference` 固化入团队基座镜像接入清单

> 用途：供基座镜像维护者在下一版各芯片镜像（昇腾推理 `v3` / 训练 `v5`、平头哥 `v3`、昆仑芯、寒武纪）中直接合入监控诊断组件 `flagperf-inference`，与现有三组件（`flagos-device-context`、`flagmemory`、`flagrt-framework-adapter`）保持完全一致的 `wheels.lock` + `Dockerfile.repro` + `smoke.py` 固化规范。
> 制品锁：[`package.lock.json`](package.lock.json) · 构建脚本：[`tools/build_wheel.sh`](tools/build_wheel.sh) · 固化形态冒烟：[`tools/smoke_wheel.py`](tools/smoke_wheel.py) · 实测证据：[`evidence/wheel-smoke-0.3.1.json`](evidence/wheel-smoke-0.3.1.json)

## 1. 为什么适合直接固化进所有基座镜像

1. **定位对齐**：[运行时层交付与验收方案](../../docs/运行时层交付与验收方案-20261207.md)明确运行时层包含五个组件（设备执行上下文、任务调度引擎、显存池管理器、推理与训练运行支撑、监控诊断）；前三个组件已完成 wheel 固化，本组件补齐「监控诊断」最后一环。
2. **纯 Python、零强制依赖、跨芯片通用**：`flagperf_inference-0.3.1-py3-none-any.whl` 仅 `785 KiB`（`803,665 B`），`requires-python >= 3.9`，`dependencies = []`，安装使用 `--no-index --no-deps --no-cache-dir`，不修改镜像内 `torch` / `torch_npu` / `vllm` / `transformers` / `triton` 任何包。
3. **单一包覆盖推理、训练观测与离线报告**：安装包同时提供 `flagprof` CLI（`init` / `run` / `record` / `watch` / `telemetry` / `inspect` / `report` / `delivery`）、`flagprof.training`（含收编后的 `ObservationSession`，外部训练循环无需再手工拷贝 `flagscale_adapter.py` 或配 `PYTHONPATH`）、全部 6 厂商契约与离线报告静态资源。
4. **不引入 `FlagPerf` 大仓历史杂项**：只固化轻量的 `flagperf-inference` wheel，`base/`、`operation/` 与历史 `training/` 脚本不烤入基座镜像。

## 2. 发布状态（`FlagRT/FlagPerf` 侧已完成）

`0.3.1` 源码与可复现制品已完成合入、打标、公开 Release 上传与下载校验，三方一致（`Tag v0.3.1 git archive → wheel`、`sdist → wheel` 与公开 Release 下载字节 SHA-256 完全一致）：

1. [x] `FlagPerf` `dev-zkm`（`ec0b427f`）已通过 [PR #23](https://github.com/FlagRT/FlagPerf/pull/23) 合入 `FlagRT/FlagPerf` `dev-1.0`（合入提交 `a35bc3310a67b05ff77669264353246560fdab11`）；
2. [x] 已在 `a35bc331` 上推送注释 Tag `v0.3.1` 并发布稳定版 GitHub Release [`v0.3.1`](https://github.com/FlagRT/FlagPerf/releases/tag/v0.3.1)（`2026-12-21T03:20:41Z`），上传并校验公开下载的 `flagperf_inference-0.3.1-py3-none-any.whl`（`803,665 B`，SHA-256 `97612597…`）与 `flagperf_inference-0.3.1.tar.gz`（`694,752 B`，SHA-256 `e23df323…`）；固定 `SOURCE_DATE_EPOCH=1797819969` 从 Tag `v0.3.1` 或 Release sdist 重建可复现完全一致的 SHA-256；
3. [x] [`package.lock.json`](package.lock.json) 已更新为 `commit: "a35bc3310a67b05ff77669264353246560fdab11"`、`branch: "dev-1.0"`、`published: true`、`published_at: "2026-12-21T03:20:41Z"`，可直接并入下一版基座镜像 `wheels.lock`。

## 3. 镜像配方直接复用片段

### 3.1 `assets/wheels.lock` 追加行

```text
976125978d0c114c210b18537b46d14c3dad5dd92d30fffbdb2c85827286918c flagperf_inference-0.3.1-py3-none-any.whl https://github.com/FlagRT/FlagPerf/releases/download/v0.3.1/flagperf_inference-0.3.1-py3-none-any.whl
```

### 3.2 `Dockerfile.repro` 追加指令（遵循 `ENV-SPEC.md` 单条 `pip install` 对应单 wheel 规则）

```dockerfile
COPY assets/wheels/flagperf_inference-0.3.1-py3-none-any.whl /opt/flagrt/runtime-wheels/
RUN "$PYTHON_BIN" -m pip install --no-index --no-deps --no-cache-dir /opt/flagrt/runtime-wheels/flagperf_inference-0.3.1-py3-none-any.whl
```

### 3.3 `smoke.py` 与 `baked_provenance.py` 追加条目

- `dev/images/<lineage>/v<N>/smoke.py` 的 `PACKAGES`：
  ```python
  ("flagperf-inference", "flagprof", "0.3.1", "__version__"),
  ```
- `baked_provenance.py` 的 `PACKAGES`：
  ```python
  "flagperf-inference": ("flagprof", "__version__"),
  ```

## 4. 伴随纯 Python 依赖建议：`accelerate==1.10.1`（供多卡 TP2 使用）

现行昇腾推理 `v2` 与训练 `v4` 镜像已预装 `transformers==5.5.3`，但未装 `accelerate`。在执行 `transformers` 原生 `tp_plan="auto"`（含 F04 双卡 TP2 推理/通信分析及其他多卡 HF 负载）时会直接因缺少 `accelerate` 报错。

建议随下一版镜像一并评估固化（或暂登记至环境层 `env_packages`）：

```text
3621cff60b9a27ce798857ece05e2b9f56fcc71631cfb31ccf71f0359c311f11 accelerate-1.10.1-py3-none-any.whl https://files.pythonhosted.org/packages/25/18/f42c44d8f21b42654605568621c51065620c11a8431b5b4e131274e5e151/accelerate-1.10.1-py3-none-any.whl
```

- 体积 `374,909 B`（366 KiB），纯 Python `py3-none-any`，在 `train-v4` 中已于第三批 F04 验证过 `--no-deps` 安装且不覆盖任何基座包。
- `accelerate` 不属于 `flagperf-inference` 强制依赖；不装它不影响单卡 profiling、精度差分、停滞诊断、设备遥测与训练观测。

## 5. 宿主机侧复用说明

同一份 `flagperf_inference-0.3.1-py3-none-any.whl` 也可直接在宿主机（Python ≥ 3.9）离线安装：

```bash
python3 -m pip install --user --no-index --no-deps flagperf_inference-0.3.1-py3-none-any.whl
flagprof --version
```

安装后即可在宿主机直接使用 `flagprof watch`（F05 完整 DCMI 遥测）、`flagprof telemetry check`、`flagprof inspect` 与 `flagprof report`（零卡离线查看/重绘报告），无需手动设置 `PYTHONPATH`。

## 6. 固化形态冒烟实测摘要

已在现行两套锁定镜像上以 `--network=none`、无 NPU、零仓挂载、零 `PYTHONPATH`、`PYTHONSAFEPATH=1`、`cwd=/tmp` 完成实测（完整机器记录见 [`evidence/wheel-smoke-0.3.1.json`](evidence/wheel-smoke-0.3.1.json)）：

| 现行基座镜像 | 父镜像原无此包 | 安装包差集 | `site-packages` + `RECORD` 校验 | 既有三组件共存 | 6 厂商契约 + `ObservationSession` 无 `torch` 导入 | `cpu-demo` 端到端 HTML 报告 | 结果 |
|---|---|---|---|---|---|---|---|
| `ascend-infer-vllm/v2` (`69db39d9…`) | 是 | 仅新增 `flagperf-inference==0.3.1` | 通过（`safe_path=true`，`shadow_paths=[]`） | 通过（`0.4.0` / `0.3.0` / `0.4.0`） | 通过（6/6 契约，`torch_imported=false`） | 通过（`122,245 B`） | **PASS** |
| `ascend-train-comm/v4` (`9d3b597d…`) | 是 | 仅新增 `flagperf-inference==0.3.1` | 通过（`safe_path=true`，`shadow_paths=[]`） | 通过（`0.4.0` / `0.3.0` / `0.4.0`） | 通过（6/6 契约，`torch_imported=false`） | 通过（`122,245 B`） | **PASS** |
