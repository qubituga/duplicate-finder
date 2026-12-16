# 重复文件整理工具 / Duplicate Finder

<p align="center"><img src="icon.png" width="160" alt="重复文件整理工具图标"></p>

> 硬盘越用越满，同一个视频在三个文件夹里各存一份，还改了名，肉眼根本认不出来。
> 这个工具替你把它们找出来——但绝不直接删你的文件。

中英文双语的重复文件整理工具，思路参考开源项目 [Czkawka](https://github.com/qarmin/czkawka)，
为影视素材、照片库这类大文件场景而做：动辄几百 MB 的视频副本，一眼就能算出能腾出多少空间。

A bilingual (Chinese/English) duplicate-file finder inspired by
[Czkawka](https://github.com/qarmin/czkawka), built for large media libraries:
it finds renamed copies of the same video or photo set and tells you exactly
how much space you can reclaim — without ever deleting anything directly.

## 它怎么判断"重复" / How it detects duplicates

三步筛，宁可慢一点，不误报：

1. **按大小分组** — 大小不同的文件不可能是同一份，直接排除
2. **部分指纹** — 读文件头尾算指纹，快速筛掉同大小不同内容的文件
3. **完整 SHA-256** — 剩下的逐字节算全量哈希，完全一致才算重复

所以：改了名的副本能找出来；同大小、内容不同的文件不会误报。

Three passes: group by size → partial hash → full SHA-256.
Renamed copies are caught; same-size different-content files are not false positives.

## 安全设计 / Safety first

整理文件最怕误删，这个工具的每一步都留了后路：

- **扫描只读**，不会动你的任何文件
- 副本只移到桌面「重复文件隔离区」，**不直接删除**，确认无误后你再自己删隔离区
- 移动保留原始路径结构并逐条写日志，**一键还原**到原位置
- 跳过 `.fcpbundle` / `.photoslibrary` / `.app` 等包文件内部，避免弄坏剪辑素材库和照片库
- 硬链接不算重复；一组文件不允许全部勾选，**至少保留一份**
- 跨硬盘移动前先检查目标空间，不够就停，不会移一半塞满系统盘

Scanning is read-only. Copies go to a quarantine folder on your Desktop —
never deleted — with a per-file log and one-click restore. Package bundles
(`.fcpbundle`, `.photoslibrary`, `.app`, …) are skipped entirely, hard links
are ignored, and you can never select every copy in a group.

## 使用方法 / Usage

### macOS 原生窗口 App

在自己的 Mac 上一条命令编译生成 App（需要 Xcode 命令行工具）：

```bash
git clone https://github.com/qubituga/duplicate-finder.git
cd duplicate-finder
bash build-app.sh
```

生成的「重复文件整理.app」在桌面上，双击打开，有自己的窗口，不跳浏览器。

### 网页版界面（跨平台）

零依赖，只用 Python 标准库，自动打开浏览器：

```bash
python3 dedupe.py
```

### 命令行扫描

```bash
python3 dedupe.py /path/to/folder --min-size 1 --json report.json
```

## 界面流程 / Workflow

1. 点「添加文件夹/硬盘」，选要整理的盘或目录（可多选）
2. 设最小文件大小（默认 1MB），点「开始扫描」，进度实时显示
3. 结果按组列出，每组标明能腾出的空间；点「自动勾选多余副本」按保留规则勾好
   （保留路径最短 / 最新 / 最旧一份），也可以手动调整
4. 点「把勾选的移到隔离区」，副本进入桌面隔离区
5. 后悔了点「还原上次移动」，全部回到原位

界面右上角一键切换中英文。/ One click switches the UI between Chinese and English.

## 文件说明 / Files

| 文件 | 说明 |
|---|---|
| `dedupe.py` | 扫描引擎 + 本地网页界面（零依赖，Python 标准库） |
| `main.swift` | macOS 原生窗口壳（Cocoa + WKWebView） |
| `build-app.sh` | 一键编译 App 到桌面并打开 |

## 常见问题 / FAQ

**会不会把我的素材库弄坏？**
不会。Final Cut 素材库、照片库、App 等包文件整体跳过，不进内部扫描。

**移走的副本去哪了？**
桌面「重复文件隔离区」文件夹，保留原来的路径结构，附移动日志。
确认保留的那份没问题后，删掉整个隔离区即可真正腾出空间。

**为什么不直接删除？**
因为误删不可逆。隔离区这一步，就是给你反悔的机会。

## 关于 / About

作者：诺布钍呷（Nubu Tuga），导演、演员。
这个工具诞生于整理自己影视素材硬盘的真实需求——先自己用顺手，再分享出来。

## 许可 / License

MIT — 自由使用、修改、分发，保留版权声明即可。
