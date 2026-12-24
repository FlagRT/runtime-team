# thead-ppu-runtime v3 离线归档

镜像离线包由三部分组成：镜像压缩包、文件校验值清单 `SHA256SUMS` 和独立回读日志 `readback.log`（把压缩包载入 Docker 后核对镜像 ID 与组件版本的原始记录）。归档实体的存放位置与最近校验日期登记在本目录的 `BACKUP.local`（机器相关，不入库）。

## 归档方式

构建机实测 `docker info` 输出 `Storage Driver: overlay2`。按[镜像 TODO 第 21 条的归档机制](../../TODO.md)，该存储驱动用 `docker save` 导出镜像、用 `docker load` 载回，导出的压缩包保留镜像层、配置和镜像 ID（镜像内容的唯一标识）。`overlayfs` 加 containerd snapshotter（另一种镜像存储方式）会出现静默漏层，只有这种情况才改用 `docker export` / `docker import` 兜底。分发前须校验压缩包并实际回读。父镜像体积较大，导出前先确认落盘位置的可用空间。

| 文件 | 内容 | 镜像 ID | 镜像仓摘要（镜像仓库中的内容摘要） | 大小（字节） | SHA-256（文件校验值） |
|---|---|---|---|---|---|
| `thead-ppu-runtime-v3-x86_64.tar.gz` | `flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64` | `sha256:12186e4d1773badd35d00f4af7af483f0da196450ea11ff4b43b510b081f3e31` | 无（镜像尚未推送到镜像仓） | 23210629692 | `ddb74a57a5f209d79282ff15341d3e6e4eb6e0fa2daa7b5746482bab35583b84` |

- 镜像的构建时间与完整 image ID 见[产物登记时点](REBUILD.md#产物登记时点)。
- 镜像内预装三个运行时组件：设备执行上下文 0.5.0、显存池管理器 0.3.0、框架接入 0.4.0。
- 镜像内的 vllm-plugin-fl 为非 editable 的源码安装副本，版本串 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`，镜像标签 `io.flagrt.vllm_plugin_fl.ref` 记同一提交号。
- 固化形态冒烟（镜像内无卡快速核对）的结果见[冒烟结果](evidence/summary.json)，总判定为通过。
- 独立回读实测：清单校验 `sha256sum -c SHA256SUMS` 输出 `OK`；`docker load` 退出码 0；
  读回的完整镜像 ID 与上表逐字一致；从该 ID 起的短期容器（无设备映射、无网络、不挂载目录）
  实测四个固化件的版本与加载位置均符合镜像基线，加载位置都在镜像内
  `/usr/local/lib/python3.12/site-packages/` 下。回读原始记录为归档目录的 `readback.log`。
- 回读形态的范围：上述回读在本构建机执行，该机本就有同一镜像。它证明归档包能完整读出、
  读回的镜像 ID 与发布基线一致、镜像内四个固化件正确；**未**证明在一台没有该镜像的机器上
  能从零载入。隔离还原环境的回读待补。
- 空间口径：本机 Docker 引擎在保存与载入期间会把镜像的未压缩内容临时写入自身临时目录，
  操作结束才清理。因此除归档包本身外，执行归档或还原的盘还须临时预留约一个未压缩镜像的
  体积。本镜像未压缩约 57 GB、归档包约 22 GiB；实测作业期间可用空间最低到过 263G
  （开工 336G、收尾 314G，`df -h` 口径）。

取得压缩包后，在存放压缩包的目录执行 `sha256sum -c SHA256SUMS` 校验文件完整（应输出 `thead-ppu-runtime-v3-x86_64.tar.gz: OK`）；也可以执行 `sha256sum thead-ppu-runtime-v3-x86_64.tar.gz` 与上表 SHA-256 比对。校验通过后再按下一节载入并核对。

## 构建成功后的归档与回读

```bash
set -o pipefail
image='flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64'
archive='thead-ppu-runtime-v3-x86_64.tar.gz'   # 在归档目录执行
docker save "$image" | gzip -c > "$archive.partial" &&
  gzip -t "$archive.partial" &&
  tar -tzf "$archive.partial" >/dev/null &&
  mv -- "$archive.partial" "$archive"
```

## 独立回读方法与结果

在构建机上另起一个无特权 Docker（rootless Docker，以普通账号身份运行，不共用系统 Docker 的镜像存储），使用单独的数据目录和 `vfs` 存储驱动（把镜像每一层按普通文件目录展开存放的存储方式）。载入前确认该 Docker 中 0 个镜像、0 个容器，然后在归档目录依次执行：

```bash
sha256sum -c SHA256SUMS
docker load --input thead-ppu-runtime-v3-x86_64.tar.gz
docker image inspect --format '{{.Id}}' flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64
docker image inspect --format '{{index .Config.Labels "io.flagrt.vllm_plugin_fl.ref"}}' flagrt/thead-ppu-runtime:vllm024-gems540-1012-components-v3-x86_64
```

读回的完整镜像 ID 应与镜像基线 `image.baseline.yaml` 中 `image.id` 的值逐字一致，`io.flagrt.vllm_plugin_fl.ref` 标签值应为 `b15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`。再核对镜像平台，并以无设备、无网络、不挂载任何目录的临时容器启动镜像内解释器 `/usr/local/bin/python3`，读取三个组件的安装版本，与镜像基线 `baked_packages` 登记的值比对；读取 vllm-plugin-fl 的安装版本串，应为 `0.3.0rc2.post3+gb15ff43d94dbe7a8ae5e8d63cf04c5daf336e977`。

回读结果在回读完成后登记，原始记录写入归档目录的 `readback.log`。

保留[锁定清单](assets/wheels.lock)中的三个原始 wheel 与 vllm-plugin-fl 源码压缩包，供离线重建与基线复核时分别恢复到 `assets/wheels/` 与 `assets/src/`。父镜像按 registry digest 从 Harbor 获取，见[重建步骤](REBUILD.md)。
