# v0.5.0 发布证据（2026-12-22）

- 发包仓 `FlagRT/flagos-device-context`：`main` 发版提交 `231027a`（tag `runtime-v0.5.0` → `231027a`）；文档核查提交 `12afb56`（仅 `RELEASE_NOTES_v0.5.0.md` §6.1 核对口径）。
- GitHub Release：https://github.com/FlagRT/flagos-device-context/releases/tag/runtime-v0.5.0 （id `492160955`，非 draft / 非 prerelease，正文 6769 字符）。
- 资产：
  - `flagos_device_context-0.5.0-py3-none-any.whl` 213,033 B
  - `flagos_device_context-0.5.0.tar.gz` 186,069 B
- SHA-256（本地 `shasum -a 256` 与 GitHub 资产 `digest` 逐字一致）：
  - `ef24fd3558bef42a9d1ffd867d28d62d6d557e5193acbd0b8d977e482105a835` wheel
  - `490cc70dc2b7e4d6a7ddc280f8e24dddba31cb96c5eb328f748c588667447be9` sdist
- 文件：
  - `verify_20261222.log`：构建 / 安装 / 冒烟 / 离线自检 / Release 侧核对 / Release URL 下载结果原文
  - `rel_check.json`：GitHub API 返回的 Release 详情（含两资产 `digest`）
- 结论边界：wheel 经 Release URL `pip download` 成功并复算一致；sdist 的 URL 直连因本机到 `release-assets.githubusercontent.com` 出口超时 / 代理 502 未下载成功，以 GitHub 资产 `digest` 与本地 sha 一致 + 资产大小一致为证；未在 PPU/910C 真机复跑新 wheel 冒烟（见 Release 已知限制）。
