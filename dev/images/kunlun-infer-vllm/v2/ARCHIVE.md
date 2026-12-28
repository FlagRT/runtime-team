# kunlun-infer-vllm v2 —— 离线归档

> 机器无关清单。实体不在仓库（`dev/images/.gitignore` 挡大二进制）；有本机实体时其绝对路径记在
> 同目录 `BACKUP.local`（不追踪）。

## 压缩包

| 项 | 值 |
|---|---|
| 文件名 | `kunlun-infer-vllm-components-v2-x86_64.image.tar.gz` |
| 字节数 | **15,494,618,521 字节**（= 14.43 GiB） |
| sha256 | **`17e0d018642217fbedda0420b0271e57cc5b839488ca485cc040c58cbee94c14`** |
| 内容 | 标准 `docker save` 包：`blobs/sha256/` 下 **32 个 blob** ＋ `index.json` ＋ `manifest.json` ＋ `oci-layout`，含等于本镜像完整镜像 ID 的 manifest blob `672ec5d0…` |
| 落盘 | 构建节点数据盘的镜像归档目录（本机实体绝对路径记在同目录 `BACKUP.local`，不追踪）；根盘零占用 |
| 定名 | 先写 `.partial`，三项完整性核验通过后才改定名；中间 tar 已删除 |

layer blob 本已是压缩内容，压缩率极低（15,570,413,056 字节 tar → 15,494,618,521 字节）。

## 产出方式

```bash
A=<数据盘归档目录>
IMG=flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64
docker save "$IMG" -o "$A/save.tar"
pigz -p 24 < "$A/save.tar" > "$A/kunlun-infer-vllm-components-v2-x86_64.image.tar.gz"
```

输出必须落**数据盘**（docker 根亦在数据盘），不占根盘；中间 tar 在压缩包定名后删除。
layer blob 本已是压缩内容，压缩率极低。镜像约 15.6 GB，归档前先 `df -h` 确认余量。

## 四项核验（产出后逐项执行并在此登记读数）

| # | 核验项 | 命令 | 实测读数（2026-12-28，构建节点 P800-C） |
|---|---|---|---|
| 1 | 内容指纹 | `sha256sum <tar.gz>` | `17e0d018642217fbedda0420b0271e57cc5b839488ca485cc040c58cbee94c14`（`.partial` 与定名后两次计算一致） |
| 2 | 压缩完整 | `pigz -t <tar.gz>` | rc=**0** |
| 3 | 包内容可完整列表 | `tar -tvzf <tar.gz>`（核 blob 数与 manifest） | rc=**0**，36 个条目 = 32 blob ＋ `blobs/` 两级目录 ＋ `index.json` ＋ `manifest.json` ＋ `oci-layout`；含等于本镜像完整镜像 ID 的 manifest blob |
| 4 | 可还原 | `docker load -i <tar.gz>`，回读 image id 与发布物逐字比对 | rc=**0**，`Loaded image: …components-v2-x86_64`；回读 `docker image inspect --format '{{.Id}}'` = `sha256:672ec5d07df4dad70c82a6ef20253d6e7fe75e33dcb641fac35c06c20bffa830`，与发布物**逐字相同** |

本机实测 `docker save` 用时 298.37 s、产出 15,570,413,056 字节 tar（32 个 blob 齐全），不是历史记录里
的 14 KB 级空壳 ⇒ 按本文下节的判定顺序走标准包路径，未用 `docker export` 替代路径，故不存在「压成
单层、image id 必变」的情形；第 4 项回读 id 与发布 id 逐字相同是实测读数，不是推断。

**仍存的限制**（限制条目 `K-15`）：第 4 项在构建机本机执行，该机本就有同一镜像，**没有证明在一台
没有该镜像的机器上能从零载入**；未为这一格单独补做异机还原演练。

## 还原

```bash
# 目标机需 ≥ ~20 GB 空闲（解包后的镜像层）
docker load -i kunlun-infer-vllm-components-v2-x86_64.image.tar.gz
docker image inspect \
  flagrt/kunlun-infer-vllm:tele4-vllm0.20.2-gems5.0.0-triton3.0.0-plugin0.2.0-poolingfix-components-v2-x86_64 \
  --format '{{.Id}}'      # 与 image.baseline.yaml 的 image.id 逐字比对；不符则归档被改过
```

还原后按镜像目录的 [`smoke.py`](smoke.py) 复核固化形态（三个固化包的发行包身份、版本、镜像内加载
位置、遮蔽路径为空，以及插件补丁那一行的原文），并跑
`python3 dev/lib/baseline.py check --image dev/images/kunlun-infer-vllm/v2`。

## 本机存储后端与 `docker save` 的适用性

本机 Docker Engine 使用 containerd snapshotter 存储后端。该后端下 `docker save` 对本机昆仑芯血统的
巨型镜像在同批次归档中工作正常（见 [`../../kunlun-operator-runtime/v3/ARCHIVE.md`](../../kunlun-operator-runtime/v3/ARCHIVE.md)
的实测读数），但历史上在该盘接近写满时曾只导出 manifest 一个 blob。判定顺序是**先实测**：
`docker save` 后核对包内 blob 数与 `docker load` 回读的 image id，核对通过即标准包可用；只在实测
失效时才走 `docker export` + `docker import --change` 的替代路径（该替代路径把镜像压成单层，
还原得到的 image id 必然与发布物不同）。缺陷登记见 [`../../TODO.md`](../../TODO.md) 待办 #21。

## 重建依赖资产

- 父镜像：厂商 FlagRelease 发布镜像，按镜像仓摘要可重新拉取（摘要见
  [`image.baseline.yaml`](image.baseline.yaml) 的 `base_image.digest`，约 15.6 GB）。
- 三个发行 wheel：来源与校验值见 [`assets/wheels.lock`](assets/wheels.lock)（合计不到 0.4 MB，
  发布页直链可取回）。
- 插件补丁：[`assets/vllm-plugin-fl-pooling-dispatch.patch`](assets/vllm-plugin-fl-pooling-dispatch.patch)，
  随仓分发，sha256 由镜像基线的 `baked_resources` 登记。

<!-- changelog:
2026-12-28 发版收口：补登离线包实体读数（14.43 GiB / sha256 17e0d018… / 32 blob）与四项核验的实测
结果（全部 rc=0，docker load 回读 image id 与发布物逐字相同）。原「本版本当前没有离线包」一节作废。
2026-12-27 首版建立：登记归档的产出方式、四项核验口径、还原与复核步骤、本机存储后端的适用性判定
顺序与重建依赖资产。本版本尚无离线包实体，产出后补登「压缩包」与「四项核验」两节的读数。
-->
