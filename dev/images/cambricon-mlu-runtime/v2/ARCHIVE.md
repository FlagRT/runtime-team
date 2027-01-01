# cambricon-mlu-runtime v2 离线归档

镜像离线包由三部分组成：镜像压缩包、文件校验值清单 `SHA256SUMS` 和核验日志 `verify.log`（清单校验、压缩包完整性与包内镜像身份核对的原始记录）。归档实体的存放位置与最近校验日期登记在本目录的 `BACKUP.local`（机器相关，不入库）。

## 归档方式

构建机实测 `docker info` 输出 `Storage Driver: overlay2`。按[镜像 TODO 第 21 条的归档机制](../../TODO.md)，该存储驱动用 `docker save` 导出镜像、用 `docker load` 载回，导出的压缩包保留镜像层、配置和镜像 ID（镜像内容的唯一标识）。`overlayfs` 加 containerd snapshotter（另一种镜像存储方式）会出现静默漏层，只有这种情况才改用 `docker export` / `docker import` 兜底。分发前须校验压缩包并核对包内镜像身份。本机 Docker 的镜像存储在大容量数据盘，归档包落在构建账号家目录；导出前先确认落盘位置的可用空间。

| 文件 | 内容 | 镜像 ID | 镜像仓摘要（镜像仓库中的内容摘要） | 大小（字节） | SHA-256（文件校验值） |
|---|---|---|---|---|---|
| `cambricon-mlu-runtime-v2-x86_64.tar.gz` | `flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64` | `sha256:c96c30abca147e8917f79b3f2075a5fa44ec4ec52c4585f40a60186128151c74` | 无（镜像尚未推送到镜像仓，见[发版说明的已知限制](../../../../docs/基座发版说明-20261227-寒武纪训练.md#已知限制)） | `3901195685` | `bd80143b6885f9b803e9d6df4d45620b2c7580733b49b062f75b1d42469a8a00` |

- 镜像的构建时间与完整 image ID 见[产物登记时点](REBUILD.md#产物登记时点)。
- 镜像内预装三个运行时组件：设备执行上下文 0.5.0、显存池管理器 0.3.0、框架接入 0.4.0。
- 固化形态冒烟（镜像内无卡快速核对）的结果见[冒烟结果](evidence/summary.json)，总判定为通过。
- 核验实测（三项，原始记录为归档目录的 `verify.log`）：清单校验 `sha256sum -c SHA256SUMS` 输出 `OK`；压缩包完整性校验 `pigz -t` 退出码 0 且可完整列表；包内清单 `manifest.json` 登记的镜像配置摘要 `c96c30abca147e8917f79b3f2075a5fa44ec4ec52c4585f40a60186128151c74` 与上表完整镜像 ID 逐字一致，包内镜像标签与上表 tag 逐字一致。
- 核验形态的范围：上述核验在本构建机执行，该机本就有同一镜像。它证明归档包完整、包内承载的就是发布基线那个镜像；**未**证明在一台没有该镜像的机器上能从零 `docker load` 载入。独立 Docker 镜像存储的回读待补。
- 空间口径：本机 Docker 引擎在保存与载入期间会把镜像的未压缩内容临时写入自身临时目录，操作结束才清理。因此除归档包本身外，执行归档或还原的盘还须临时预留约一个未压缩镜像的体积。本镜像落盘体积约 7.49 GB、归档包约 3.63 GiB。

取得压缩包后，在存放压缩包的目录执行 `sha256sum -c SHA256SUMS` 校验文件完整（应输出 `cambricon-mlu-runtime-v2-x86_64.tar.gz: OK`）；也可以执行 `sha256sum cambricon-mlu-runtime-v2-x86_64.tar.gz` 与上表 SHA-256 比对。校验通过后再按下一节载入并核对。

## 构建成功后的归档与核验

```bash
set -o pipefail
image='flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64'
archive='cambricon-mlu-runtime-v2-x86_64.tar.gz'   # 在归档目录执行
docker save "$image" | pigz -c > "$archive.partial" &&
  pigz -t "$archive.partial" &&
  tar -tzf "$archive.partial" >/dev/null &&
  mv -- "$archive.partial" "$archive"
sha256sum "$archive" | tee -a SHA256SUMS
tar -xzOf "$archive" manifest.json      # 其 Config 字段即镜像 ID，须与镜像基线逐字一致
```

## 载入与核对方法

载入前确认目标机器的 Docker 中没有同名 tag（或先按新 tag 载入再比对），然后在归档目录依次执行：

```bash
sha256sum -c SHA256SUMS
docker load --input cambricon-mlu-runtime-v2-x86_64.tar.gz
docker image inspect --format '{{.Id}}' flagrt/cambricon-mlu-runtime:2.3.0-neuware4.7.2-py312-torch2.11-torchmlu1.33.1-triton3.4.0mlu2.1.1-components-v2-x86_64
```

读回的完整镜像 ID 应与[镜像基线](image.baseline.yaml)中 `image.id` 的值逐字一致。再核对镜像平台（应为 `linux/amd64`），并以无设备、无网络、不挂载任何目录的临时容器经 `bash -lc` 启动镜像内解释器 `/flagos/bin/python3`，读取三个组件的安装版本，与镜像基线 `baked_packages` 登记的值比对。容器内核对一律经 `bash -lc`：镜像经 `BASH_ENV` 才把 `/opt/triton` 放进模块搜索路径。

保留[锁定清单](assets/wheels.lock)中的三个原始 wheel，供离线重建与基线复核时恢复到 `assets/wheels/`。父镜像按镜像仓摘要从智源 Harbor 公开匿名拉取，见[重建步骤](REBUILD.md)。
