# kunlun-infer-vllm v2 —— 离线归档

> 机器无关清单。实体不在仓库（`dev/images/.gitignore` 挡大二进制）；有本机实体时其绝对路径记在
> 同目录 `BACKUP.local`（不追踪）。

## 压缩包

**本版本当前没有离线包。** 镜像已构建并通过基线核对与固化形态冒烟，离线包随发版收口产出，
产出后在本节登记文件名、字节数、sha256 与内容说明。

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

| # | 核验项 | 命令 |
|---|---|---|
| 1 | 内容指纹 | `sha256sum <tar.gz>` |
| 2 | 压缩完整 | `pigz -t <tar.gz>` |
| 3 | 包内容可完整列表 | `tar -tvzf <tar.gz>`（核 blob 数与 manifest） |
| 4 | 可还原 | `docker load -i <tar.gz>`，回读 image id 与发布物逐字比对 |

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
2026-12-27 首版建立：登记归档的产出方式、四项核验口径、还原与复核步骤、本机存储后端的适用性判定
顺序与重建依赖资产。本版本尚无离线包实体，产出后补登「压缩包」与「四项核验」两节的读数。
-->
