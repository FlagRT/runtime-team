# kunlun-operator-runtime v3 —— 离线归档

> 机器无关清单。实体不在仓库（`dev/images/.gitignore` 挡大二进制）；本机实体的绝对路径见同目录
> `BACKUP.local`（不追踪）。

## 压缩包

| 文件 | 大小 | sha256 | 内容 |
|---|---|---|---|
| `kunlun-operator-runtime-components-v3-x86_64.image.tar.gz` | 37,139,881,247 字节 = **34.59 GiB**（`docker save` + `pigz -p 24`） | `7c9c825d4a10fbea8817da62768b71f86ba155853742e668b5b8b929d2671dfb` | `flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64`（image id `sha256:c7f5fae79012…`）完整镜像（OCI 布局，含全部 layer blob 与元数据） |

产出方式（本机 P800-C 昆仑芯共享机）：

```bash
A=/data2/xliu969/flagrt-image-backup/20261227
IMG=flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64
docker save "$IMG" -o "$A/save.tar"                 # 约 12 分钟，37,239,495,680 字节
pigz -p 24 < "$A/save.tar" > "$A/kunlun-operator-runtime-components-v3-x86_64.image.tar.gz"
```

输出落**数据盘** `/data2`（docker 根亦在该盘，归档全程该盘余量 2.3T），根盘零占用。
中间 tar 在压缩包定名后删除。layer blob 本已是压缩内容，故压缩率不到 0.3%。

## 四项核验（本机实测，全部 rc=0）

| # | 核验项 | 命令 | 读数 |
|---|---|---|---|
| 1 | 内容指纹 | `sha256sum <tar.gz>` | `7c9c825d4a10…1dfb`（本文件登记值） |
| 2 | 压缩完整 | `pigz -t <tar.gz>` | `pigz_t_rc=0`（无损坏） |
| 3 | 包内容可完整列表 | `tar -tvzf <tar.gz>` | `tar_rc=0`；32 个 blob + `index.json` + `manifest.json` + `oci-layout`，含 14.94 GB 的最大 layer，以及等于该镜像完整镜像 ID 的 manifest blob `c7f5fae7…` |
| 4 | **可还原** | `docker load -i <tar.gz>` | `load_rc=0` ⇒ `Loaded image: flagrt/kunlun-operator-runtime:2.0.0-…-components-v3-x86_64`；**回读后 image id 与发布物逐字相同**（`sha256:c7f5fae7901279096d0df971222564b86b8133a342929179a54f3b28dc0d2d5d`） |

**限制：没有做过独立还原回读。** 第 4 项在构建机本机执行，该机本就有同一镜像，所以这一次没有证明
在一台没有该镜像的机器上能从零载入。该限制登记为现行昆仑芯锁定声明的限制条目 `K-10`
（`dev/stack.lock.kunlunxin.v2.yaml` 的 `known_issues` 段，昆仑芯方向内部命名空间），解除条件是
在一台没有该镜像的同平台机器（或独立的镜像存储）上从零载入并核对镜像 ID 与固化件、把结果归档。

## 还原

```bash
# 目标机需 ≥ ~40 GB 空闲（解包后的镜像层）
docker load -i kunlun-operator-runtime-components-v3-x86_64.image.tar.gz
docker image inspect \
  flagrt/kunlun-operator-runtime:2.0.0-xpu3.6-py310-torch2.9-flagtree0.6.1-flaggems73c5aff1-components-v3-x86_64 \
  --format '{{.Id}}'      # 期望 sha256:c7f5fae79012…；若不符则归档被改过
```

还原后按镜像目录的 [`smoke.py`](smoke.py) 复核固化形态（三个固化包的发行包身份、版本、镜像内加载
位置、遮蔽路径为空），并跑 `python3 dev/lib/baseline.py check --image dev/images/kunlun-operator-runtime/v3`。

## 本机存储后端与 `docker save` 的适用性

本机 Docker Engine 使用 containerd snapshotter 存储后端（`docker info` → `Storage Driver: overlayfs` /
`driver-type: io.containerd.snapshotter.v1`）。该后端下 `docker save` 对本血统的巨型镜像**在本次归档中
工作正常**：产出 37.2 GB tar、32 个 blob 齐全、`docker load` 回读得到逐字相同的 image id（见上表）。

历史上在该后端、且 docker 根所在盘接近写满时，`docker save` 曾对本血统的镜像只导出 manifest 一个
blob 而 `docker load` 无法重建镜像（父镜像 v2 的归档即据此走 `docker export` + `docker import --change`
替代路径，见 [`../v2/ARCHIVE.md`](../v2/ARCHIVE.md)）。两种读数并存，判定顺序是**先实测**：
`docker save` 后核对包内 blob 数与 `docker load` 回读的 image id，核对通过即标准包可用；只在实测
失效时才走 `docker export` + `docker import --change` 的替代路径（该替代路径把镜像压成单层，
`docker history` 只剩一层，还原得到的 image id 必然与发布物不同）。缺陷登记见
[`../../TODO.md`](../../TODO.md) 待办 #21。

## 重建依赖资产

- 父镜像 `flagrt/kunlun-operator-runtime:2.0.0-…-x86_64`（image id `sha256:cac5ddae5f62…`，约 37.2 GB），
  其自身的离线归档见 [`../v2/ARCHIVE.md`](../v2/ARCHIVE.md)。
- 三个发行 wheel：来源与校验值见 [`assets/wheels.lock`](assets/wheels.lock)（合计不到 0.4 MB，
  发布页直链可取回）。

<!-- changelog:
2026-12-27 首版建立并随发版落实体：本版本的离线包以标准 `docker save` + `pigz` 产出并定名，
登记字节数、SHA-256 与四项核验读数（指纹 / 压缩完整 / 包内容可完整列表 / docker load 回读 image id
逐字相同）；「未做独立还原回读」作为限制写明并对应锁定声明的 K-10。
建立时曾按父镜像 v2 的既有事实写作「本血统还原走 docker import 不走 docker load」，本轮在本机实测
`docker save` 正常（37.2 GB、32 blob、load 回读 id 逐字相同）后，本文改按实测现状写标准包口径，
并把「先实测再决定是否走替代路径」的判定顺序留在「本机存储后端」一节；TODO #21 已追加该数据点。
-->
