# kunlun-operator-runtime v3 · 运行环境 env/v0（首发）

昆仑芯 P800 发布物 `kunlun-operator-runtime v3` 的首发运行环境。现行是哪一版以
`dev/images/image_list.md` 与现行锁定声明为准，不按目录名判断。本目录发布时冻结，后续修订新增
下一版目录。

## 本环境是什么

锁定镜像（image id 见 [`../../image.baseline.yaml`](../../image.baseline.yaml)）+ 一件修复载体。

| 载体 | 内容 | 生效方式 |
|---|---|---|
| 宿主组件仓根 `FlagGems/`（分支 `xliu969/kunlun-gemm-compat`，基点 `73c5aff1` = 镜像固化 FlagGems） | block-pointer 补丁 04（mm）/ 05-bmm / 06（addmm composition），吸收自编译组 `Xproject-CHKU-SZ/FlagTree` @`edca42a`（见 `compat/legacy_sdnn/PROVENANCE.txt`） | 挂载 + `PYTHONPATH`（`enable-gemm-compat.sh`），不启用则不进入 import 路径 |
| `compat/legacy_sdnn/`（编译组包原样收录） | compiler 副本生成器 `prepare.py` + patch 01/02/03 + 诊断与验收脚本；加载胶水 `gemm_compat.py`（我方追加） | 进程内显式加载（`import gemm_compat`），安装目录从不改动 |

三个运行时组件（设备执行上下文 / 显存池管理器 / 框架接入）已固化进镜像，见镜像基线的
`baked_packages`：**本环境不挂它们的组件仓、不加环境层包、不以任何方式覆盖它们**
（`env_packages: []`，`dev/ENV-SPEC.md` §3.3 规则 1）。

**显式 opt-in**：GEMM 修复不启用时，挂载的补丁源树不进入任何进程的 import 路径。要跑 GEMM 类算子
（mm/bmm/addmm）须显式启用 —— compat 是限定 SDK 版本的实验补丁，且存在数值限制（见下），启用即
视为已知悉。

## 用法

```bash
# 仓根执行；先 docker ps（共享机礼貌）+ xpu_smi 挑空闲卡
FLAGRT_MODELS_DIR=<宿主模型目录> bash dev/lib/up.sh \
  dev/images/kunlun-operator-runtime/v3/env/v0 --strict   # 核对 image id + 宿主 FlagGems commit

# 交互调试（docker exec 进容器后）：
source <本目录在容器内的路径>/enable-gemm-compat.sh
python -c "import gemm_compat; import flag_gems, torch; print('ok')"

# 脚本内（脚本第一行，任何 torch/flag_gems import 之前）：
#   import gemm_compat
```

挂载口径、设备纪律与昆仑芯实情见 [`docker-compose.yml`](docker-compose.yml) 文件头。

## 自证与验收

**`compat/legacy_sdnn/` 与自证脚本（`verify-env.sh` / `baked_origins.py` / `env_checks.py` /
`enable-gemm-compat.sh`）是验收期投放物，不是运行期依赖。** 容器只靠本目录的 `docker-compose.yml`
与锁定镜像即可起来并使用三个固化组件，这两样一个都不在运行期加载路径上。需要它们的只有两种场合：
复现本环境的验收，以及显式启用 GEMM 修复（启用脚本要把 compat 目录加进 `PYTHONPATH`，故启用前也须
先投放）。

本目录的 `compat/legacy_sdnn/` 与自证脚本是仓内普通子目录，按 `dev/ENV-SPEC.md` §3.4 红线**不作正式
挂载声明**；用时把本目录投放到容器内再执行（投放用 `docker cp`，一次投放在该容器生命周期内有效，
容器重建后须重新投放）：

```bash
C=flagrt-kunlun-v3-env-v0-p800
docker cp dev/images/kunlun-operator-runtime/v3/env/v0 "$C":/opt/flagrt-env-v0-tmp
docker exec "$C" bash -lc 'mkdir -p /opt/flagrt && mv /opt/flagrt-env-v0-tmp /opt/flagrt/env-v0'

# A 固化形态纯净口径（空 PYTHONPATH，不启用 GEMM compat）
docker exec -e PYTHONSAFEPATH=1 -e PYTHONPATH= "$C" \
  bash /opt/flagrt/env-v0/verify-env.sh --baked-only /opt/flagrt/env-v0/out
# A+B 装置自证四项 + 固化物加载位置断言（跑真卡时另给 CUDA_VISIBLE_DEVICES=<空闲卡号>）
docker exec -e PYTHONSAFEPATH=1 -e PYTHONPATH= -e CUDA_VISIBLE_DEVICES=<空闲卡号> "$C" \
  bash /opt/flagrt/env-v0/verify-env.sh /opt/flagrt/env-v0/out
```

两层判据与「Python 3.10 无 `PYTHONSAFEPATH` 时搜索路径收紧的等效办法」见
[`verify-env.sh`](verify-env.sh) 与 [`baked_origins.py`](baked_origins.py) 的文件头。
自证要点：`gemm_compat` 打印 `installed_compiler=7133710c…`（版本锁通过）与副本 sha256；
`import flag_gems` 后 `flag_gems.__file__` 应为 `/workspace/FlagGems/src/…`（补丁版）；
三个固化包的 `origin` 与 `loaded_file` 应全部落在镜像内 `site-packages`，`shadow_paths` 为空。

两条使用注意（机制使然）：

- **跑 FlagGems 自带测试须用补丁树的 tests**（`/workspace/FlagGems/tests/…`）。镜像内
  `/env/FlagGems/tests` 的 conftest 会把 `/env/FlagGems/src` 插回 import 路径最前，绕过补丁版。
- **启用 shell 内的一切 Python 进程自动生效**（含测试工具起的子进程）：compat 目录进入 `PYTHONPATH`
  后，其 `sitecustomize.py` 在解释器启动期完成全套启用（解除镜像内 scikit-build editable finder 对
  `flag_gems` 的 import 劫持 + compiler 副本挂载 + 补丁源树置前）。未 source 的 shell 完全不受影响。

## 数值限制（K-5 —— 启用前必读）

编译维度已验收（锁定镜像）：minirepro 12/12 编译通过、FlagGems pytest `test_accuracy_mm` 18 passed、
扩展 mm/bmm/addmm 99 passed。**数值维度未收口**（编译组修复中，独立跟踪）：

| 形状 | 实测 | 结论 |
|---|---|---|
| 64×64×64 fp32 | 三次重测相对误差 1.02 / 0.29 / 0.72（**非确定性**；同输入 vendor 原生 `torch.mm` 误差 1.3e-5） | **结果不可信，禁用于任何关键路径**；命中时以 vendor 原生 mm 兜底 |
| 64×64×64 bf16 | 超绝对容差 4.5×（相对误差 6.0e-3） | 同上，慎用 |
| 大形状 fp16/bf16（如 15×160×1024、495×5333×71） | 超我组绝对容差 1.6×~9.8×，相对误差仅 2.8e-4~6e-3 | 累加/舍入口径之争（裁定中）；对绝对误差敏感的消费方暂以 vendor 兜底 |

判据与规避详见 `dev/issues/` 数值 case（K-5 / B15）。**你的形状不在已验矩阵（pytest 18/99 +
minirepro 12 组）内时，先自测再用于关键路径。**

## 适用前提（版本锁）

compat 包限定 SDK 版本，`gemm_compat` 启用时强制校验（漂移即拒绝）：compiler.py sha256
`7133710c0153…`；配套 libtriton.so `28942c20acad…`；flagtree `0.6.1+xpu3.6` / torch 2.9.0 /
triton 3.6.0。完整清单见 `compat/legacy_sdnn/README.md`「精确适用版本」与 `PROVENANCE.txt`。

## 维护与退役

本环境的 compat 载体为过渡形态：编译组数值修复（B15）到货并复验后出下一版环境目录，或直接升级
flagtree wheel（走镜像配方层，届时 compat 目录与补丁分支整体退役）。上游 flagos-ai 正式吸收修复前，
补丁分支不并 FlagGems `dev-1.0`。决策依据：ADR-0010。

## 目录内容

| 文件 | 是什么 |
|---|---|
| `docker-compose.yml` | 启动与装配（显式从头撰写，不继承任何既有环境） |
| `env.baseline.yaml` | 版本事实（`baseline.py export` 生成，不手工编辑） |
| `enable-gemm-compat.sh` | GEMM 修复显式启用（shell 层：环境变量 + import 路径） |
| `verify-env.sh` | 装置自证入口（固化物加载位置断言 + 装置四项） |
| `baked_origins.py` | 固化物出处记录器（三个时点断言，落 `imports.json`） |
| `env_checks.py` | 装置四项判据（自 v2 的 `env/v1/verify-env.sh` 原样移植） |
| `compat/legacy_sdnn/` | 编译组 compat 包**原样收录** + 我方加载胶水 `gemm_compat.py` |

<!-- changelog:
2026-12-27 首版建立（ADR-0038 §3.4 / §9.2 / §14.4）：镜像内已固化三组件 ⇒ env_packages 为空、
三个组件仓一个不挂；挂载按组件仓根逐个显式声明（只有 FlagGems 一项），不挂协作仓整根；
compat 包与自证脚本按 ENV-SPEC §3.4 红线不作正式挂载声明，改为投放进容器；
装置四项判据自 v2 的 env/v1 原样移植并补固化物口径的加载位置断言。
-->
