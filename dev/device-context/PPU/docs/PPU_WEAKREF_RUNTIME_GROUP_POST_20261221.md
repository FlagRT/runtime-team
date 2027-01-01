# runtime 群求证帖（2026-12-21）—— Exit-time weakref UAF on Stream/Event：各芯片栈能否复现？

> 用途：发 runtime 方向群，请各家在自己的芯片栈上跑一遍最小复现并回帖。**结论分支预先写死**：
> ① **≥1 家独立复现**（除 910C/PPU 之外）⇒ 走总组转达厂商修（修法参考 PyTorch PR #183403 + Ascend PR #41596）；
> ② **无人复现** ⇒ 改判「PPU（+910C 该版 torchnpu）环境特异」，回退重查。
> 关联材料：`PPU/docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md`（173 行，含厂商反馈正文）· 910C A/B `910C/docs/ASCEND_WEAKREF_EXIT_UAF_20261103.md` · 证据 `PPU/probes/s06_exit_segv_20261026_out/`（12 份判别日志）· `PPU/probes/weakref_check_20261103_out/`（`wrfix.c` + 4 判据）· `910C/probes/weakref_check_20261103_out/`。

## 可直接粘贴的一段（一页）

> **标题**：Exit-time `SIGSEGV`（rc=139）：给 `Stream` 挂 `weakref` 并被回收，任何后端子类都可能踩
>
> 背景：PyTorch 2.8 起官方给 `Stream`/`Event` 父类（`THPStream`/`THPEvent`）加了 weakref 支持并在析构里 `PyObject_ClearWeakRefs()`；但 Python 对静态类型**不链式调用父类 dealloc**，各硬件后端子类若覆写 `tp_dealloc()` 时没显式调父类清理，弱引用书签就悬空 ⇒ 解释器退出期段错误（`rc=139`）。上游：PyTorch PR #183403；昇腾已修：Ascend/pytorch PR #41596。
>
> 我方在 **PPU-ZW810E（torch 2.10.0 / py3.12）** 上 4/4 复现、**910C（torch 2.10.0+cpu / torch_npu 2.10.0）** 同构 A/B：A 臂（torch_npu 2.10.0）`rc=139`、weakref 回调不触发；B 臂（2.10.0.post7）`rc=0`、回调触发。判别矩阵三必要条件（同时满足才崩）：① 对象是 `torch.cuda.Stream`（或 Event）；② 挂了 `weakref`；③ 该对象被回收。去任一条件 `rc=0`。
>
> 最小复现（**不含我方任何框架代码**，不要加 `gc.collect()`，必须看进程退出码）：
> ```python
> import sys, weakref
> N = int(sys.argv[1])
> import torch
> refs = []
> for _ in range(N):
>     s = torch.cuda.Stream()
>     refs.append(weakref.ref(s))
>     del s
> print("reached end, normal exit ...", flush=True)
> # 运行：python3 -u pure_repro.py 1   → 观察 echo $?（现网 PPU：139；910C torch_npu 2.10.0：139；post7：0）
> ```
> 更可靠的判据是 **weakref 回调是否被触发**（`weakref.ref(obj, cb)` + `del obj`）：`ref()() is None` 两臂都成立、不能当判据。
>
> 想请各家做一件事：在**自有芯片栈**跑上面 10 行（N=1 与 N=30 各 2 轮），回帖：芯片 / torch 与插件版本 / rc / 回调是否触发。
> - 有 ≥1 家（除已 repro 的 910C/PPU 外）独立复现 ⇒ 我方走总组转达厂商按 PR #41596 的修法把 `tp_dealloc` 补上父类清理；
> - 若各家都不复现 ⇒ 我方改判「PPU/该版 torch_npu 环境特异」并重查。
>
> 我方已自保（不改平台）：运行时层**不再对平台对象建弱引用**（三张登记表全改强持有），且 PPU 侧做了 `tp_dealloc` 运行时等价补丁（`wrfix.c`，先 `PyObject_ClearWeakRefs` 再回跳原 dealloc）：Stream/Event 回调 False→True、rc 139→0，验收读数（离线 118/0/1、smoke 46/0、不变式 4/4）逐字不变。细节与 12 份原始日志见 `dev/device-context/PPU/docs/PPU_VENDOR_WEAKREF_ISSUE_20261026.md`。

## 回帖记录（待填；发群后逐条登记）

| 家 / 人 | 栈（torch / 插件） | 最小复现 rc（N=1 / N=30） | weakref 回调 | 回帖原文/结论 | 时间 |
|---|---|---|---|---|---|
| （待回帖） | | | | | |

> 结论分支判定：**回帖数 ≥1 家独立复现 ⇒ 转总组→厂商（修法 = `THNPStream_dealloc`/`THNPEvent_dealloc` 补 `PyObject_ClearWeakRefs`，见 910C `2.10.0.post7` 与 `wrfix.c`）；全不复现 ⇒ 改判环境特异、重查。**
