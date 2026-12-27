# kunlun-operator-runtime v3 —— 离线归档

> 机器无关清单。实体不在仓库；本机实体的绝对路径见同目录 `BACKUP.local`（不追踪）。

## 现状：尚未制作离线包

本版本当前**没有已制作的离线包**；可还原途径为按 [`REBUILD.md`](REBUILD.md) 从父镜像重建
（父镜像在本机时为分钟级：本层只装三个纯 Python wheel）。离线包制作完成后，压缩包文件名、
字节数、SHA-256 与独立回读结果登记在本文件。

## ⚠️ 还原方式是 `docker import`，不是 `docker load`

与 [`../v2/ARCHIVE.md`](../v2/ARCHIVE.md) 同理，这是**本血统的既有事实**：本机 Docker Engine 使用
containerd snapshotter 存储后端（`docker info` → `Storage Driver: overlayfs` /
`driver-type: io.containerd.snapshotter.v1`）。该后端下 `docker save` 对本血统的镜像只导出
manifest blob 一个，`docker load` 无法重建镜像，且与「镜像是不是 `docker commit` 产物」无关
（v2 是正规 `docker build` 产物、同样失败）。

因此本血统的离线包用 `docker export`（导出容器展平后的 rootfs 为单层 tar）+ `docker import --change`
重放 `ENV`/`CMD`/`WORKDIR`/`LABEL` 元数据。代价：镜像 layer 历史丢失（`docker history` 只会显示
一层），rootfs 内容与运行行为与原镜像一致。目标机器的 Docker 不使用 containerd snapshotter 后端时
`docker save`/`docker load` 应正常工作，可按 [`REBUILD.md`](REBUILD.md) + `build.sh` 重新构建后
另存一份标准 `docker save` tar。

**元数据重放须覆盖本层打出的标签**：`org.opencontainers.image.title` /
`org.opencontainers.image.version` / `org.opencontainers.image.base.name` /
`io.flagrt.release.stage`，以及自父镜像继承的 `io.flagrt.python.version` /
`io.flagrt.flagtree.version` / `io.flagrt.flag_gems.commit` —— 后三者是
`baseline.py check --image` 的核对项，丢失即核对失败。

## 制作方法（本血统口径）

```bash
REF=flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64
# 专用容器，docker create 后不启动 —— 导出的是镜像层展平后的 rootfs，不含任何运行痕迹
docker create --name flagrt-kunlun-v3-export-src "$REF" bash
docker export flagrt-kunlun-v3-export-src | pigz -p 32 > kunlun-operator-runtime-v3-rootfs.tar.gz
docker rm flagrt-kunlun-v3-export-src            # 用完即删
sha256sum kunlun-operator-runtime-v3-rootfs.tar.gz
```

归档盘位：P800-C 的 `/data1`（5.4T 可用）或 `/data2`（2.4T 可用，docker 根在此）。
**不要往 P800-D 的根盘写大文件**（根盘余量约 5.6G）。

## 载入与核对方法

```bash
pigz -dc kunlun-operator-runtime-v3-rootfs.tar.gz | docker import \
  --change 'WORKDIR /root' \
  --change 'CMD ["bash"]' \
  <各 ENV 与 LABEL 的 --change，取自原镜像 docker image inspect 的 .Config> \
  - "$REF-imported"
```

载入后必须核对，核对通过才算回读成功：

1. 目标解释器读三个固化包的版本与加载位置（`site-packages` 内、发行包记录拥有）；
2. `baseline.py check --image dev/images/kunlun-operator-runtime/v3`（镜像 ID 会因 `docker import`
   而改变，故回读核对以包面与标签为准，镜像 ID 不一致属 `docker import` 机制使然，须在回读记录中
   写明实测值）；
3. `smoke.py` 的固化形态检查（需把其中的镜像身份判据对准回读出的镜像）。

## 重建依赖资产

- 父镜像 `flagrt/kunlun-operator-runtime:2.0.0-…-x86_64`（image id `sha256:cac5ddae5f62…`，约 37.2 GB），
  其自身的离线归档见 [`../v2/ARCHIVE.md`](../v2/ARCHIVE.md)。
- 三个发行 wheel：来源与校验值见 [`assets/wheels.lock`](assets/wheels.lock)（合计不到 0.4 MB，
  发布页直链可取回）。

<!-- changelog:
2026-12-27 首版建立：记录本血统「还原走 docker import 不走 docker load」的既有事实及其原因、
本层制作与回读方法、元数据重放须覆盖的标签清单、归档盘位纪律；本版本的离线包尚未制作，
制作后在本文件登记压缩包字节数与 SHA-256。
-->
