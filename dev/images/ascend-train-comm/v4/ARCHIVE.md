# ascend-train-comm v4 离线归档

归档实体存于构建节点的大容量数据盘。每台机器上的绝对路径及最近校验时间写在同目录的 `BACKUP.local`，该文件由各机维护。

## 归档方式

昇腾构建机 910c-11 实测 `docker info` 输出 `Storage Driver: overlay2`。按[镜像 TODO 第 21 条的归档机制](../../TODO.md)，该后端使用 `docker save` / `docker load`，保留镜像层、配置与 ID；`overlayfs` 加 containerd snapshotter 的静默漏层场景才使用 `export/import` 兜底。分发前须校验压缩包并实际回读。

| 文件 | 内容 | image ID | registry digest | 大小（字节） | SHA-256 |
|---|---|---|---|---|---|
| `ascend-train-comm-v4-cann-shmem1.6.0-arm64.tar.gz` | `flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64` | `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc` | 无（离线分发） | `11533248733` | `23f3e09e4ed76f302d062cffd67397523a7cf86a33dc33986e8182cb91b541c9` |

- 构建时间为 `2026-12-18T11:02:23.893782077Z`（UTC）。
- 固化内容为设备执行上下文 0.4.0、显存池管理器 0.3.0、框架接入 0.4.0 和 cann-shmem 1.6.0。
- 固化形态冒烟为 `PASS`，三个组件均通过版本、导入、镜像内加载位置、包归属和安装记录核对，cann-shmem 通过 pip 版本和镜像内安装位置核对，父镜像中四个包均查不到。见[固化形态冒烟结果](evidence/summary.json)。
- 离线包、`SHA256SUMS` 与独立回读原始日志 `readback.log` 同目录分发。

## 构建成功后的归档与回读

```bash
set -o pipefail
image='flagrt/ascend-operator-runtime-comm:2.0.0-flagtree3.5-routeA-cann9.0-py311-torch2.10-flagcx0.13.0g4e0e0cb-components-cann-shmem1.6.0-v4-arm64'
archive='ascend-train-comm-v4-cann-shmem1.6.0-arm64.tar.gz'   # 在归档数据盘目录执行
docker save "$image" | gzip -c > "$archive.partial" &&
  gzip -t "$archive.partial" &&
  tar -tzf "$archive.partial" >/dev/null &&
  mv -- "$archive.partial" "$archive"
```

## 独立回读方法与结果

在归档目录执行下列命令。先将 `RESTORE_DOCKER_HOST` 指向同平台、初始为空的独立 Docker，将 `IMAGE_BASELINE` 指向仓内[镜像基线](image.baseline.yaml)。

```bash
set -e
: "${RESTORE_DOCKER_HOST:?请指向独立 Docker}"
: "${IMAGE_BASELINE:?请填写镜像基线的路径}"
sha256sum -c SHA256SUMS
test -z "$(docker --host "$RESTORE_DOCKER_HOST" image ls -aq)"
docker --host "$RESTORE_DOCKER_HOST" load --input ascend-train-comm-v4-cann-shmem1.6.0-arm64.tar.gz
image=$(python3 -c 'import sys,yaml; print(yaml.safe_load(open(sys.argv[1]))["image"]["ref"])' "$IMAGE_BASELINE")
expected=$(python3 -c 'import sys,yaml; print(yaml.safe_load(open(sys.argv[1]))["image"]["id"])' "$IMAGE_BASELINE")
actual=$(docker --host "$RESTORE_DOCKER_HOST" image inspect --format '{{.Id}}' "$image")
test "$actual" = "$expected"
printf 'image_id_match=%s\n' "$actual"
```

**独立回读通过。** 从发布机的 `overlay2` 保存镜像，在同机 Linux arm64 的独立无特权 Docker 存储（`vfs`，载入前 0 镜像、0 容器）中完成回读。`docker load` 退出码为 0，读回的完整 image ID 为 `sha256:9d3b597d60b684714de00a848f65c880ab4ba823d7efa19ef5eead6bb83b12cc`，与发布基线逐字一致（`cmp` 退出码为 0）。在隔离 Docker 中以无设备、无网络容器读取 Python 发行元数据，四个实装版本均与基线一致。

保留[锁定清单](assets/wheels.lock)中的四个原始 wheel，供离线重建与基线复核时恢复到 `assets/wheels/`。父镜像取得方式见[父镜像归档说明](../v3/ARCHIVE.md)。
