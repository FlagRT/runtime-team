# e2e-vllm-kv-offload-ascend：`npu-smi info` → 每 die 一行（TAB 分隔，未排序）
#   die  AICore%  HBM已用MB  进程数  进程明细
# die 号 = npu-smi 的 Phy-ID = 宿主 /dev/davinci<N> 的 N。进程表只给 (NPU, Chip)，
# 所以按设备行建 (NPU, Chip) → Phy-ID 的回查表，不假定编号公式。
# 设备行的三种行（910C，npu-smi 26.1.1 实测，竖线处为单元格边界）：
#   | 0     Ascend910  | OK   | 199.4  33  0 / 0 |                  NPU 行
#   | 0     0          | 0000:9D:00.0 | 30  0 / 0  25953/ 65536 |   芯片行：AICore、Memory、HBM 并在同一格
#   | 0       0        | 1509169 | python | 22859 | NA |         进程行：NPU、Chip、PID、进程名、显存 MB
# AICore 取 BusId 之后的首个 token；HBM 已用取行尾最后一组「已用/总量」——
# 这样即使某版 npu-smi 把三列拆成三格也不受影响。

# NPU 行（Name 列是 Ascend 开头的型号）：记下当前 NPU 号
/^\| +[0-9]+ +Ascend/ {
    s = $0; sub(/^\| +/, "", s); split(s, a, " "); cur = a[1]; next
}
# 芯片行（第三列是 BusId）
/^\| +[0-9]+ +[0-9]+ +\| +[0-9A-Fa-f]+:[0-9A-Fa-f]+/ {
    split($0, f, "|")
    split(f[2], g, " "); phy = g[2]; phyof[cur "," g[1]] = phy; seen[phy] = 1
    split(f[4], k, " "); ai[phy] = k[1]
    if (match($0, /[0-9]+ *\/ *[0-9]+ *\| *$/)) {
        t = substr($0, RSTART, RLENGTH); sub(/ *\/ *[0-9]+ *\| *$/, "", t); hbm[phy] = t
    } else {
        hbm[phy] = "?"
    }
    next
}
# 进程行（第三列是 PID）
/^\| +[0-9]+ +[0-9]+ +\| +[0-9]+ +\|/ {
    split($0, f, "|")
    split(f[2], g, " "); p = phyof[g[1] "," g[2]]; if (p == "") next
    split(f[3], h, " "); split(f[5], m, " ")
    cnt[p]++; det[p] = det[p] sprintf("%s%s(%sMB)", (det[p] == "" ? "" : " "), h[1], m[1])
    next
}
END { for (p in seen) printf "%s\t%s\t%s\t%d\t%s\n", p, ai[p], hbm[p], cnt[p] + 0, det[p] }
