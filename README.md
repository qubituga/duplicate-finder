# 重复文件整理工具 / Duplicate Finder

中英文双语的重复文件整理工具，思路参考开源项目 [Czkawka](https://github.com/qarmin/czkawka)：
按文件大小分组 → 部分指纹筛选 → 完整 SHA-256 确认，改名的副本也能识别，
同大小不同内容不会误报。

A bilingual (Chinese/English) duplicate-file finder inspired by
[Czkawka](https://github.com/qarmin/czkawka): group by size, filter by partial
hash, confirm with full SHA-256. Renamed copies are detected; same-size
different-content files are not false positives.

## 安全设计 / Safety first

- 扫描只读，不动你的文件 / Scanning is read-only
- 副本只移到桌面「隔离区」，不直接删除，可一键还原
  Copies are moved to a quarantine folder on the Desktop, never deleted, and can be restored
- 跳过 `.fcpbundle` / `.photoslibrary` / `.app` 等包文件内部，避免弄坏素材库
  Package bundles (`.fcpbundle`, `.photoslibrary`, `.app`, …) are skipped entirely
- 硬链接不算重复；一组文件不允许全部勾选，至少保留一份
  Hard links are not duplicates; you cannot select every copy in a group
- 跨盘移动前检查目标空间；移动过程逐条写日志
  Free-space check before cross-disk moves; per-file move log

## 使用 / Usage

macOS 原生窗口 App（在自己的 Mac 上编译）：

```bash
bash build-app.sh
```

也可以直接跑网页版界面（自动打开浏览器）：

```bash
python3 dedupe.py
```

命令行扫描：

```bash
python3 dedupe.py /path/to/folder --min-size 1 --json report.json
```

## 文件 / Files

- `dedupe.py` — 扫描引擎 + 本地网页界面（零依赖，仅 Python 标准库）
- `main.swift` — macOS 原生窗口壳（WKWebView）
- `build-app.sh` — 一键编译 App 到桌面

## 许可 / License

MIT
