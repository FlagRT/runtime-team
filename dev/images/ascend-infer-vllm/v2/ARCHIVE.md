# ascend-infer-vllm v2 离线归档

镜像离线包存放在构建机 910c-11（主机名 `npu1-11`）的大容量数据盘目录 `/mnt/raid/user_cache/xliu969/ascend-infer-vllm-v2-archive/`。该目录包含镜像压缩包、文件校验值清单 `SHA256SUMS` 和独立回读日志 `readback.log`（把压缩包载入 Docker 后核对镜像 ID 与组件版本的原始记录）三个文件。

## 归档方式

昇腾构建机 910c-11 实测 `docker info` 输出 `Storage Driver: overlay2`。按[镜像 TODO 第 21 条的归档机制](../../TODO.md)，该存储驱动用 `docker save` 导出镜像、用 `docker load` 载回，导出的压缩包保留镜像层、配置和镜像 ID（镜像内容的唯一标识）。`overlayfs` 加 containerd snapshotter（另一种镜像存储方式）会出现静默漏层，只有这种情况才改用 `docker export` / `docker import` 兜底。分发前须校验压缩包并实际回读。

| 文件 | 内容 | 镜像 ID | 镜像仓摘要（镜像仓库中的内容摘要） | 大小（字节） | SHA-256（文件校验值） |
|---|---|---|---|---|---|
| `ascend-infer-vllm-v2-arm64.tar.gz` | `flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64` | `sha256:69db39d9e82f68708edf7e0422f6eccca9648cf2457b151cf8e9a57cb9483581` | 无（镜像尚未推送到镜像仓，见[发版说明的已知限制](../../../../docs/基座发版说明-20261219-昇腾推理.md#已知限制)） | `6470635691` | `7e1e2f5ca9088d9444adde85c372d700b36d06e5fd42edea619dbff8a2ee2e30` |

- 镜像构建时间为 `2026-12-18T08:05:36.309970297Z`（UTC）。
- 镜像内预装三个运行时组件：设备执行上下文 0.4.0、显存池管理器 0.3.0、框架接入 0.4.0。
- 固化形态冒烟（镜像内无卡快速核对）结果为 `PASS`：三个组件的版本、能否导入、镜像内加载位置、包归属和安装记录均核对通过，父镜像中查不到这三个包。见[固化形态冒烟结果](evidence/summary.json)。

取得压缩包后，在存放压缩包的目录执行 `sha256sum -c SHA256SUMS` 校验文件完整（应输出 `ascend-infer-vllm-v2-arm64.tar.gz: OK`）；也可以执行 `sha256sum ascend-infer-vllm-v2-arm64.tar.gz` 与上表 SHA-256 比对。校验通过后再按下一节载入并核对。

## 构建成功后的归档与回读

```bash
set -o pipefail
image='flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64'
archive='ascend-infer-vllm-v2-arm64.tar.gz'   # 在归档数据盘目录执行
docker save "$image" | gzip -c > "$archive.partial" &&
  gzip -t "$archive.partial" &&
  tar -tzf "$archive.partial" >/dev/null &&
  mv -- "$archive.partial" "$archive"
```

## 独立回读方法与结果

在构建机 910c-11 上另起一个无特权 Docker（rootless Docker，以普通账号身份运行，不共用系统 Docker 的镜像存储），使用单独的数据目录和 `vfs` 存储驱动（把镜像每一层按普通文件目录展开存放的存储方式）。载入前确认该 Docker 中 0 个镜像、0 个容器，然后在归档目录依次执行：

```bash
sha256sum -c SHA256SUMS
docker load --input ascend-infer-vllm-v2-arm64.tar.gz
docker image inspect --format '{{.Id}}' flagrt/ascend-infer-vllm:v0.20.2rc1-a3-components-v2-arm64
```

读回的完整镜像 ID 应与[镜像基线](image.baseline.yaml)中 `image.id` 的值逐字一致。再核对镜像平台，并以无设备、无网络、不挂载任何目录的临时容器启动镜像内解释器 `/usr/local/python3.11.15/bin/python3`，读取三个组件的安装版本，与镜像基线 `baked_packages` 登记的值比对。

**独立回读通过。** 载入前 `driver=vfs`、`images=0`、`containers=0`；压缩包校验输出 `ascend-infer-vllm-v2-arm64.tar.gz: OK`；`docker load` 退出码为 0；读回的完整镜像 ID 为 `sha256:69db39d9e82f68708edf7e0422f6eccca9648cf2457b151cf8e9a57cb9483581`，与发布基线逐字一致（逐字比较结果为 0）；读回平台为 `linux/arm64`；镜像内三个组件版本为 `flagos-device-context==0.4.0`、`flagmemory==0.3.0`、`flagrt-framework-adapter==0.4.0`，与基线一致（版本比较结果为 0）；回读结论为 `readback_result=PASS`。原始记录见同目录 `readback.log`。

保留[锁定清单](assets/wheels.lock)中的三个原始 wheel，供离线重建与基线复核时恢复到 `assets/wheels/`。父镜像取得方式见[父镜像归档说明](../v1/ARCHIVE.md)。
