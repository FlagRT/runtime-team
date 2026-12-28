# thead-ppu-runtime v4 离线归档

镜像离线包由三部分组成：镜像压缩包、文件校验值清单 `SHA256SUMS` 和独立回读日志 `readback.log`（把压缩包载入 Docker 后核对镜像 ID 与组件版本的原始记录）。归档实体的存放位置与最近校验日期登记在本目录的 `BACKUP.local`（机器相关，不入库）。

## 当前状态

本镜像的离线包尚未产出。归档入口的前置检查比对了镜像未压缩体量与构建机数据盘的可用字节：镜像未压缩体量 41,747,796,395 字节、可用 33,141,248,000 字节，判可用量低于镜像未压缩体量后停住，**既未启动导出也未启动回读**，归档作业返回 1。下表与下面两节是归档件产出时要走的口径与判据，体量、校验值与回读结果在产出后登记。该限制登记为[现行锁定声明](../../../stack.lock.thead-ppu.v2.yaml)限制清单的 `P-4`（平头哥方向内部命名空间）。本目录的归档件与 `v2` 目录登记的那份父镜像归档件是两件东西，父镜像那份不是本镜像的离线包。

## 归档方式

构建机实测 `docker info` 输出 `Storage Driver: overlay2`。按[镜像 TODO 第 21 条的归档机制](../../TODO.md)，该存储驱动用 `docker save` 导出镜像、用 `docker load` 载回，导出的压缩包保留镜像层、配置和镜像 ID（镜像内容的唯一标识）。`overlayfs` 加 containerd snapshotter（另一种镜像存储方式）会出现静默漏层，只有这种情况才改用 `docker export` / `docker import` 兜底。分发前须校验压缩包并实际回读。

| 文件 | 内容 | 镜像 ID | 镜像仓摘要（镜像仓库中的内容摘要） | 大小（字节） | SHA-256（文件校验值） |
|---|---|---|---|---|---|
| `thead-ppu-runtime-v4-x86_64.tar.gz` | `flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64` | 待归档后登记 | 无（镜像尚未推送到镜像仓） | 待归档后登记 | 待归档后登记 |

- 镜像的构建时间与完整 image ID 见[产物登记时点](REBUILD.md#产物登记时点)。
- 镜像内预装三个运行时组件：设备执行上下文 0.5.0、显存池管理器 0.3.0、框架接入 0.4.0。
- 固化形态冒烟（镜像内无卡快速核对）的结果见[冒烟结果](evidence/summary.json)。
- 独立回读实测：待归档后登记。判据为清单校验 `sha256sum -c SHA256SUMS` 输出 `OK`、`docker load` 退出码 0、读回的完整镜像 ID 与镜像基线逐字一致，以及从该 ID 起的短期容器（无设备映射、无网络、不挂载目录）中三个固化件的版本与加载位置均符合镜像基线。回读原始记录写入归档目录的 `readback.log`。
- 空间口径：导出按下一节的管道把 `docker save` 的输出直接压缩，未压缩的 tar 不落盘，因此导出侧只需容纳压缩包本身；而在一台没有该镜像的机器上**还原**时，`docker load` 会把镜像的未压缩内容写入 Docker 自身的数据目录，故还原机须另备约一个未压缩镜像的空间。本镜像未压缩体积以父镜像 41.7 GB 加三个纯 Python wheel 的增量计。执行归档与回读时的实测可用空间在归档完成后登记。

取得压缩包后，在存放压缩包的目录执行 `sha256sum -c SHA256SUMS` 校验文件完整（应输出 `thead-ppu-runtime-v4-x86_64.tar.gz: OK`）；也可以执行 `sha256sum thead-ppu-runtime-v4-x86_64.tar.gz` 与上表 SHA-256 比对。校验通过后再按下一节载入并核对。

## 构建成功后的归档与回读

```bash
set -o pipefail
image='flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64'
archive='thead-ppu-runtime-v4-x86_64.tar.gz'   # 在归档目录执行
docker save "$image" | gzip -c > "$archive.partial" &&
  gzip -t "$archive.partial" &&
  tar -tzf "$archive.partial" >/dev/null &&
  mv -- "$archive.partial" "$archive"
```

## 独立回读方法与结果

在归档目录依次执行：

```bash
sha256sum -c SHA256SUMS
docker load --input thead-ppu-runtime-v4-x86_64.tar.gz
docker image inspect --format '{{.Id}}' flagrt/thead-ppu-runtime:1.0.0-ppu3.6-py312-torch2.10.0-flagtree0.7.0-triton3.6.0-components-v4-x86_64
```

读回的完整镜像 ID 应与镜像基线 `image.baseline.yaml` 中 `image.id` 的值逐字一致。再核对镜像平台，并以无设备、无网络、不挂载任何目录的临时容器启动镜像内解释器 `/usr/local/bin/python3`，读取三个组件的安装版本，与镜像基线 `baked_packages` 登记的值比对。

回读结果在回读完成后登记，原始记录写入归档目录的 `readback.log`。

保留[锁定清单](assets/wheels.lock)中的三个原始 wheel，供离线重建与基线复核时恢复到 `assets/wheels/`。父镜像按 image ID 从本机镜像库或 [`v2` 的离线包](../v2/ARCHIVE.md)获取，见[重建步骤](REBUILD.md)。
