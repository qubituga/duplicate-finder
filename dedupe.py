#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重复文件整理工具 / Duplicate File Finder
思路参考开源项目 Czkawka：按文件大小分组 -> 部分指纹 -> 完整 SHA-256 指纹确认。
安全原则：只扫描出报告；整理时只把多余副本移动到隔离区，绝不直接删除；可一键还原。
"""
import argparse
import csv
import hashlib
import json
import os
import queue
import shutil
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime

APP_NAME = "重复文件整理 v2 / Duplicate Finder v2"
# 包文件（看起来是文件夹、其实是一个整体）绝不进扫描：移走里面的文件会弄坏素材库/应用
SKIP_DIR_SUFFIXES = (".app", ".photoslibrary", ".fcpbundle", ".imovielibrary",
                     ".aplibrary", ".musiclibrary", ".tvlibrary", ".logicx",
                     ".band", ".framework", ".bundle", ".kext", ".plugin", ".component")
SKIP_DIR_NAMES = {".Spotlight-V100", ".fseventsd", ".Trashes", "$RECYCLE.BIN", ".git"}
QUARANTINE_MARK = "重复文件隔离区"
CHUNK = 1024 * 1024
PARTIAL = 1024 * 1024

STRINGS = {
    "zh": {
        "title": "重复文件整理工具",
        "add_folder": "添加文件夹/硬盘",
        "remove_folder": "移除选中",
        "scan": "开始扫描",
        "cancel": "取消",
        "min_size": "最小文件 (MB):",
        "keep_rule": "保留规则:",
        "keep_shortest": "保留路径最短的一份",
        "keep_oldest": "保留最早的一份",
        "keep_newest": "保留最新的一份",
        "auto_select": "自动勾选多余副本",
        "move": "把勾选的移到隔离区",
        "restore": "还原上次移动",
        "export": "导出报告",
        "lang": "English",
        "folders": "要扫描的文件夹/硬盘（可加多个，跨盘找重复）:",
        "ready": "就绪。先添加文件夹或硬盘，再点开始扫描。扫描只读，不会动你的文件。",
        "scanning": "正在扫描…",
        "hashing": "正在计算指纹确认…",
        "done": "扫描完成：{groups} 组重复，{files} 个多余副本，可腾出 {size}。",
        "none": "扫描完成：没有发现重复文件。",
        "cancelled": "已取消。",
        "group": "第 {i} 组 · 每个 {size} · 共 {n} 份",
        "keep": "保留",
        "dup": "副本",
        "confirm_move": "将把 {n} 个文件移到隔离区（不删除，可还原）：\n{path}\n\n确定吗？",
        "moved": "已移动 {n} 个文件到隔离区，腾出 {size}。\n隔离区：{path}\n确认没问题后，过几天你再自己删除隔离区。",
        "restored": "已还原 {n} 个文件。",
        "no_selection": "还没有勾选任何文件。",
        "no_folder": "请先添加至少一个文件夹或硬盘。",
        "exported": "报告已导出：{path}",
        "errors": "有 {n} 个文件读不了（权限或已断开），已跳过。",
        "all_checked": "有 {n} 组把每一份都勾上了——这样会把这一组全移走、一份不留。请每组至少留一份没勾的，再移动。",
        "not_enough_space": "桌面所在盘空间不够：要从别的盘移过来 {need}，桌面盘只剩 {free}。先腾空间，或分批勾选移动。没有移动任何文件。",
        "move_errors": "有 {n} 个文件没移成（已跳过，其余已移好并记了日志）。",
        "choose_log": "选择隔离区里的移动日志 (_移动日志_move_log.json)",
    },
    "en": {
        "title": "Duplicate File Finder",
        "add_folder": "Add Folder / Drive",
        "remove_folder": "Remove Selected",
        "scan": "Start Scan",
        "cancel": "Cancel",
        "min_size": "Min file size (MB):",
        "keep_rule": "Keep rule:",
        "keep_shortest": "Keep shortest path",
        "keep_oldest": "Keep oldest",
        "keep_newest": "Keep newest",
        "auto_select": "Auto-select extra copies",
        "move": "Move checked to quarantine",
        "restore": "Undo last move",
        "export": "Export report",
        "lang": "中文",
        "folders": "Folders / drives to scan (add several to find duplicates across drives):",
        "ready": "Ready. Add a folder or drive, then start the scan. Scanning is read-only.",
        "scanning": "Scanning…",
        "hashing": "Verifying with fingerprints…",
        "done": "Done: {groups} duplicate groups, {files} extra copies, {size} reclaimable.",
        "none": "Done: no duplicates found.",
        "cancelled": "Cancelled.",
        "group": "Group {i} · {size} each · {n} copies",
        "keep": "KEEP",
        "dup": "copy",
        "confirm_move": "Move {n} files to quarantine (not deleted, can be restored):\n{path}\n\nContinue?",
        "moved": "Moved {n} files to quarantine, reclaiming {size}.\nQuarantine: {path}\nDelete it yourself in a few days once you are sure.",
        "restored": "Restored {n} files.",
        "no_selection": "Nothing is checked yet.",
        "no_folder": "Please add at least one folder or drive first.",
        "exported": "Report exported: {path}",
        "errors": "Skipped {n} unreadable files (permission or disconnected).",
        "all_checked": "{n} group(s) have every copy checked, which would move all of them and keep none. Leave at least one copy unchecked in each group.",
        "not_enough_space": "Not enough space on the Desktop drive: {need} must be copied from other drives, only {free} free. Free up space or move in smaller batches. Nothing was moved.",
        "move_errors": "{n} file(s) could not be moved (skipped; the rest were moved and logged).",
        "choose_log": "Choose the move log in the quarantine folder (_移动日志_move_log.json)",
    },
}


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024.0


def partial_hash(path, size):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(PARTIAL))
        if size > PARTIAL * 2:
            f.seek(-PARTIAL, os.SEEK_END)
            h.update(f.read(PARTIAL))
    h.update(str(size).encode())
    return h.hexdigest()


def full_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            data = f.read(CHUNK)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def iter_files(roots, min_bytes, cancel_event=None, progress=None):
    seen_real = set()
    seen_inode = set()  # 硬链接是同一个文件本体，不算重复、移了也不腾空间
    count = 0
    all_candidates = []
    for root in roots:
        root = os.path.abspath(os.path.expanduser(root))
        if os.path.isfile(root):
            all_candidates.append(root)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            if cancel_event is not None and cancel_event.is_set():
                return
            # 跳过隔离区、系统垃圾目录和包文件（.fcpbundle/.photoslibrary/.app 等整体）
            dirnames[:] = [d for d in dirnames
                           if QUARANTINE_MARK not in d
                           and d not in SKIP_DIR_NAMES
                           and not d.lower().endswith(SKIP_DIR_SUFFIXES)
                           and not (dirpath == root and d in
                                    ("System", "Library", "private", "usr", "bin", "sbin",
                                     "etc", "var", "dev", "cores", "opt", "Volumes"))]
            for name in filenames:
                if name.startswith("._") or name == ".DS_Store":
                    continue
                all_candidates.append(os.path.join(dirpath, name))
            if progress and len(all_candidates) % 2000 < len(filenames):
                progress(len(all_candidates), dirpath)
    # 路径短的优先：硬链接/重叠目录只留最短路径那个名字进结果
    all_candidates.sort(key=lambda x: (len(x), x))
    for path in all_candidates:
        if cancel_event is not None and cancel_event.is_set():
            return
        try:
            if os.path.islink(path):
                continue
            real = os.path.realpath(path)
            if real in seen_real:
                continue
            seen_real.add(real)
            st = os.stat(path)
            inode_key = (st.st_dev, st.st_ino)
            if inode_key in seen_inode:
                continue
            seen_inode.add(inode_key)
        except OSError:
            continue
        if st.st_size < max(min_bytes, 1):
            continue
        count += 1
        if progress and count % 200 == 0:
            progress(count, path)
        yield {"path": path, "size": st.st_size, "mtime": st.st_mtime}

def find_duplicates(roots, min_bytes=0, cancel_event=None, progress=None):
    """返回 (groups, errors)。groups: [{'size':int,'hash':str,'files':[fileinfo,...]}]"""
    errors = []
    by_size = defaultdict(list)
    for info in iter_files(roots, min_bytes, cancel_event, progress):
        by_size[info["size"]].append(info)
    if cancel_event is not None and cancel_event.is_set():
        return [], errors

    by_partial = defaultdict(list)
    total_candidates = sum(len(v) for v in by_size.values() if len(v) > 1)
    done = 0
    for size, files in by_size.items():
        if len(files) < 2:
            continue
        for info in files:
            if cancel_event is not None and cancel_event.is_set():
                return [], errors
            try:
                key = (size, partial_hash(info["path"], size))
            except OSError as e:
                errors.append(f"{info['path']}: {e}")
                continue
            by_partial[key].append(info)
            done += 1
            if progress and done % 50 == 0:
                progress(done, info["path"], total_candidates)

    groups = []
    for (size, _), files in by_partial.items():
        if len(files) < 2:
            continue
        by_full = defaultdict(list)
        for info in files:
            if cancel_event is not None and cancel_event.is_set():
                return [], errors
            try:
                by_full[full_hash(info["path"])].append(info)
            except OSError as e:
                errors.append(f"{info['path']}: {e}")
        for digest, same in by_full.items():
            if len(same) > 1:
                same.sort(key=lambda x: x["path"])
                groups.append({"size": size, "hash": digest, "files": same})
    groups.sort(key=lambda g: g["size"] * (len(g["files"]) - 1), reverse=True)
    return groups, errors


def choose_keeper(files, rule="shortest"):
    if rule == "oldest":
        return min(files, key=lambda x: (x["mtime"], x["path"]))
    if rule == "newest":
        return max(files, key=lambda x: (x["mtime"], x["path"]))
    return min(files, key=lambda x: (len(x["path"]), x["path"]))


def default_quarantine():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(os.path.expanduser("~/Desktop"), f"{QUARANTINE_MARK}_{stamp}")


def groups_fully_checked(groups, checked):
    """返回每一份都被勾选的组数——这种移动会一份不留，必须拦下。"""
    return sum(1 for g in groups
               if g["files"] and all(f["path"] in checked for f in g["files"]))


def quarantine_space_check(paths, quarantine_dir):
    """跨盘移动等于复制到桌面盘。先核对桌面盘装不装得下，装不下就不动任何文件。
    返回 (够不够, 需要字节, 可用字节)。同盘移动不占新空间，不计入。"""
    parent = quarantine_dir
    while parent and not os.path.exists(parent):
        parent = os.path.dirname(parent)
    try:
        dest_dev = os.stat(parent or "/").st_dev
        free = shutil.disk_usage(parent or "/").free
    except OSError:
        return True, 0, 0
    need = 0
    for src in paths:
        try:
            st = os.stat(src)
        except OSError:
            continue
        if st.st_dev != dest_dev:
            need += st.st_size
    return need <= free, need, free


def move_to_quarantine(paths, quarantine_dir):
    """移动文件到隔离区。日志在移动前就建好、每移好一个就更新一次，
    中途断电/拔盘/磁盘满也不会丢记录；单个文件失败跳过继续。
    返回 (日志路径, 成功列表, 失败列表)。绝不覆盖已有文件。"""
    os.makedirs(quarantine_dir, exist_ok=True)
    log_path = os.path.join(quarantine_dir, "_移动日志_move_log.json")
    log, errors = [], []

    def write_log():
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump({"time": datetime.now().isoformat(), "moves": log, "errors": errors},
                      f, ensure_ascii=False, indent=2)

    write_log()
    for src in paths:
        if not os.path.isfile(src):
            errors.append({"src": src, "error": "not found"})
            write_log()
            continue
        try:
            rel = src.lstrip("/")
            dest = os.path.join(quarantine_dir, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            base, ext = os.path.splitext(dest)
            i = 1
            while os.path.exists(dest):
                dest = f"{base} ({i}){ext}"
                i += 1
            shutil.move(src, dest)
            log.append({"src": src, "dest": dest})
        except OSError as e:
            errors.append({"src": src, "error": str(e)})
        write_log()
    return log_path, log, errors


def restore_from_log(log_path):
    with open(log_path, encoding="utf-8") as f:
        data = json.load(f)
    restored = 0
    for item in reversed(data.get("moves", [])):
        src, dest = item["src"], item["dest"]
        if os.path.isfile(dest) and not os.path.exists(src):
            os.makedirs(os.path.dirname(src), exist_ok=True)
            shutil.move(dest, src)
            restored += 1
    return restored


def verify_quarantine(progress=None):
    """核对桌面隔离区每个文件在原盘/桌面是否还有一模一样的原件（SHA-256），
    并统计隔离区内部重复。返回 (总文件数, 有原件数, 找不到原件列表, 内部重复组数)。"""
    import collections
    desktop = os.path.expanduser("~/Desktop")
    qroots = [os.path.join(desktop, d) for d in os.listdir(desktop)
              if d.startswith("重复文件隔离区") and os.path.isdir(os.path.join(desktop, d))]
    qfiles = []
    for qr in qroots:
        for root, dirs, files in os.walk(qr):
            for fn in files:
                if fn not in ("_移动日志_move_log.json", ".DS_Store"):
                    qfiles.append(os.path.join(root, fn))
    if not qfiles:
        return 0, 0, [], 0
    # 原件搜索范围：桌面（除隔离区）+ 所有外置卷
    search_roots = [desktop]
    if os.path.isdir("/Volumes"):
        for v in os.listdir("/Volumes"):
            vp = os.path.join("/Volumes", v)
            if os.path.isdir(vp) and not os.path.islink(vp):
                search_roots.append(vp)
    by_size = collections.defaultdict(list)
    for vol in search_roots:
        for root, dirs, files in os.walk(vol):
            dirs[:] = [d for d in dirs if not d.startswith(".")
                       and os.path.join(root, d) not in qroots]
            for fn in files:
                p = os.path.join(root, fn)
                try:
                    by_size[os.path.getsize(p)].append(p)
                except OSError:
                    pass
    matched, unmatched = 0, []
    hash_cache, qhash = {}, collections.defaultdict(list)
    for i, q in enumerate(qfiles):
        size = os.path.getsize(q)
        qh = full_hash(q)
        qhash[(size, qh)].append(q)
        found = False
        for c in by_size.get(size, []):
            if c not in hash_cache:
                try:
                    hash_cache[c] = full_hash(c)
                except OSError:
                    hash_cache[c] = None
            if hash_cache[c] == qh:
                found = True
                break
        if found:
            matched += 1
        else:
            unmatched.append(q)
        if progress and (i + 1) % 200 == 0:
            progress(f"正在核对隔离区与原盘… {i+1}/{len(qfiles)} / Verifying {i+1}/{len(qfiles)}")
    internal_dups = sum(1 for v in qhash.values() if len(v) > 1)
    return len(qfiles), matched, unmatched, internal_dups


def export_report(groups, out_path, rule="shortest"):
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["组号 Group", "每个大小 Size", "保留/副本 Keep/Copy", "路径 Path", "修改时间 Modified"])
        for i, g in enumerate(groups, 1):
            keeper = choose_keeper(g["files"], rule)
            for info in g["files"]:
                w.writerow([i, human_size(g["size"]),
                            "保留 KEEP" if info is keeper else "副本 copy",
                            info["path"],
                            datetime.fromtimestamp(info["mtime"]).strftime("%Y-%m-%d %H:%M")])


# ---------------- GUI（本地网页版，避开 macOS 深色模式下 Tk 文字看不见的问题） ----------------
def run_gui(open_browser=True):
    import json as _json
    import subprocess
    import webbrowser
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse

    state = {"groups": [], "cancel": threading.Event(), "scanning": False,
             "progress": "", "error": "", "last_log": None, "done_msg": "", "verifying": False, "verify_msg": ""}

    PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>重复文件整理工具 / Duplicate Finder</title>
<style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:24px;background:#f5f5f7;color:#1d1d1f}
h1{font-size:22px} button{font-size:15px;padding:7px 14px;border-radius:8px;border:1px solid #c7c7cc;background:#fff;cursor:pointer}
button.primary{background:#0a84ff;color:#fff;border-color:#0a84ff}
button:disabled{opacity:.45;cursor:default}
#status{background:#fff3cd;border:1px solid #e6cf7a;border-radius:8px;padding:10px 12px;margin:14px 0;font-weight:600;word-break:break-all}
.group{background:#fff;border:1px solid #ddd;border-radius:10px;padding:10px 14px;margin:10px 0}
.group h3{margin:4px 0 8px;font-size:15px}
label.file{display:block;padding:3px 0;word-break:break-all}
.keep{color:#0a7d2c;font-weight:700}.dup{color:#b26a00}
.file{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.file .path{flex:1;min-width:280px;word-break:break-all}
.mini{font-size:13px;padding:3px 10px;border:1px solid #b9c4d6;border-radius:14px;background:#eef3fb;cursor:pointer;white-space:nowrap}
.mini:hover{background:#dbe7fa}
input[type=text]{width:520px;font-size:15px;padding:6px;border-radius:6px;border:1px solid #c7c7cc}
select,input[type=number]{font-size:15px;padding:5px}
.row{margin:10px 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#folders{font-weight:600}
</style></head><body>
<h1 id="title">重复文件整理工具</h1>
<div class="row"><button onclick="toggleLang()" id="langBtn">English</button></div>
<div class="row">
 <button class="primary" onclick="choose()" id="addBtn">添加文件夹/硬盘</button>
 <span id="folders"></span>
</div>
<div class="row">
 <span id="minLabel">最小文件 (MB):</span><input type="number" id="minMb" value="1" min="0" style="width:70px">
 <span id="keepLabel">保留规则:</span>
 <select id="rule"><option value="shortest">保留路径最短的一份</option>
 <option value="oldest">保留最早的一份</option><option value="newest">保留最新的一份</option></select>
</div>
<div class="row">
 <button class="primary" id="scanBtn" onclick="scan()">开始扫描</button>
 <button id="cancelBtn" onclick="cancel()" disabled>取消</button>
 <button onclick="autoSelect()" id="autoBtn">自动勾选多余副本</button>
 <button onclick="move()" id="moveBtn">把勾选的移到隔离区</button>
 <button onclick="restore()" id="restoreBtn">还原上次移动</button>
 <button onclick="verify()" id="verifyBtn">核对隔离区与原盘</button>
 <a href="/api/report.csv"><button id="exportBtn">导出报告</button></a>
</div>
<div id="status">就绪。先添加文件夹或硬盘，再点开始扫描。扫描只读，不会动你的文件。</div>
<div id="results"></div>
<script>
let lang='zh', folders=[], groups=[];
const S={zh:{title:'重复文件整理工具',add:'添加文件夹/硬盘',min:'最小文件 (MB):',keep:'保留规则:',
scan:'开始扫描',cancel:'取消',auto:'自动勾选多余副本',move:'把勾选的移到隔离区',restore:'还原上次移动',verify:'核对隔离区与原盘',
exp:'导出报告',ready:'就绪。先添加文件夹或硬盘，再点开始扫描。扫描只读，不会动你的文件。',
group:(i,s,n)=>`第 ${i} 组 · 每个 ${s} · 共 ${n} 份`,keepTag:'保留',dupTag:'副本',
confirmMove:n=>`将把 ${n} 个文件移到桌面隔离区（不删除，可还原），确定吗？`,noSel:'还没有勾选任何文件。',
noFolder:'请先添加至少一个文件夹或硬盘。',reveal:'打开位置',openFile:'打开文件'},
en:{title:'Duplicate File Finder',add:'Add Folder / Drive',min:'Min file size (MB):',keep:'Keep rule:',
scan:'Start Scan',cancel:'Cancel',auto:'Auto-select extra copies',move:'Move checked to quarantine',
restore:'Undo last move',verify:'Verify quarantine vs originals',exp:'Export report',ready:'Ready. Add a folder or drive, then start the scan. Scanning is read-only.',
group:(i,s,n)=>`Group ${i} · ${s} each · ${n} copies`,keepTag:'KEEP',dupTag:'copy',
confirmMove:n=>`Move ${n} files to quarantine on Desktop (not deleted, can be restored)?`,noSel:'Nothing is checked yet.',
noFolder:'Please add at least one folder or drive first.',reveal:'Show in Folder',openFile:'Open File'}};
function t(k){return S[lang][k]}
function applyLang(){document.getElementById('title').textContent=t('title');
document.getElementById('addBtn').textContent=t('add');document.getElementById('minLabel').textContent=t('min');
document.getElementById('keepLabel').textContent=t('keep');document.getElementById('scanBtn').textContent=t('scan');
document.getElementById('cancelBtn').textContent=t('cancel');document.getElementById('autoBtn').textContent=t('auto');
document.getElementById('moveBtn').textContent=t('move');document.getElementById('restoreBtn').textContent=t('restore');document.getElementById('verifyBtn').textContent=t('verify');
document.getElementById('exportBtn').textContent=t('exp');
document.getElementById('langBtn').textContent=lang==='zh'?'English':'中文';render();}
function toggleLang(){lang=lang==='zh'?'en':'zh';applyLang();}
async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});return r.json();}
async function choose(){const r=await api('/api/choose');if(r.path&&!folders.includes(r.path)){folders.push(r.path);}
document.getElementById('folders').textContent=folders.join('  |  ');}
async function scan(){if(!folders.length){alert(t('noFolder'));return;}
document.getElementById('scanBtn').disabled=true;document.getElementById('cancelBtn').disabled=false;
await api('/api/scan',{folders:folders,min_mb:parseFloat(document.getElementById('minMb').value||0),rule:document.getElementById('rule').value});
poll();}
async function poll(){const r=await (await fetch('/api/status')).json();
document.getElementById('status').textContent=r.progress||r.done_msg||t('ready');
if(r.scanning){setTimeout(poll,600);return;}
document.getElementById('scanBtn').disabled=false;document.getElementById('cancelBtn').disabled=true;
groups=r.groups||[];render();}
async function cancel(){await api('/api/cancel');}
async function revealFile(ep){await api('/api/reveal',{path:decodeURIComponent(ep)});}
async function openFile(ep){await api('/api/open',{path:decodeURIComponent(ep)});}
function render(){const el=document.getElementById('results');el.innerHTML='';
groups.forEach((g,i)=>{const d=document.createElement('div');d.className='group';
let h=`<h3>${t('group')(i+1,g.size_human,g.files.length)}</h3>`;
g.files.forEach(f=>{const ep=encodeURIComponent(f.path);
h+=`<div class="file"><input type="checkbox" class="dupcheck" value="${ep}" ${f.checked?'checked':''}>
<span class="${f.keep?'keep':'dup'}">${f.keep?t('keepTag'):t('dupTag')}</span><span class="path">${f.path}</span>
<button class="mini" onclick="revealFile('${ep}')">${t('reveal')}</button>
<button class="mini" onclick="openFile('${ep}')">${t('openFile')}</button></div>`;});
d.innerHTML=h;el.appendChild(d);});}
function checkedPaths(){return [...document.querySelectorAll('.dupcheck:checked')].map(c=>decodeURIComponent(c.value));}
async function autoSelect(){const r=await api('/api/autoselect',{rule:document.getElementById('rule').value});groups=r.groups||groups;render();}
async function move(){const paths=checkedPaths();if(!paths.length){alert(t('noSel'));return;}
if(!confirm(t('confirmMove')(paths.length)))return;
const btn=document.getElementById('moveBtn');btn.disabled=true;
document.getElementById('status').textContent='正在移动到隔离区，大文件需要时间，请勿关闭页面和终端… Moving, please wait…';
try{const r=await api('/api/move',{paths:paths});showStatus(r.msg||r.error||'');
if(r.groups){groups=r.groups;render();}}
catch(e){showStatus('移动请求出错，文件可能已移走——先看桌面隔离区和移动日志，别重复点移动。/ Move request failed; check the quarantine folder and log before retrying.');}
finally{btn.disabled=false;}}
let statusTimer=null;
function showStatus(msg){const el=document.getElementById('status');el.textContent=msg;
clearTimeout(statusTimer);statusTimer=setTimeout(()=>{el.textContent=t('ready');},4000);}
async function restore(){const r=await api('/api/restore');showStatus(r.msg||r.error||'');}
async function verify(){const btn=document.getElementById('verifyBtn');btn.disabled=true;
document.getElementById('status').textContent='正在核对隔离区与原盘，大文件需要时间… Verifying, please wait…';
await api('/api/verify');
const timer=setInterval(async()=>{const r=await (await fetch('/api/verify-status')).json();
if(r.progress)document.getElementById('status').textContent=r.progress;
if(!r.verifying){clearInterval(timer);btn.disabled=false;showStatus(r.msg||'');}},1000);}
applyLang();
</script></body></html>"""

    def groups_payload(rule="shortest"):
        out = []
        for g in state["groups"]:
            keeper = choose_keeper(g["files"], rule)
            out.append({"size": g["size"], "size_human": human_size(g["size"]),
                        "files": [{"path": f["path"], "keep": f is keeper,
                                   "checked": f is not keeper} for f in g["files"]]})
        return out

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send_json(self, obj):
            data = _json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def read_json(self):
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            try:
                return _json.loads(self.rfile.read(n).decode("utf-8"))
            except Exception:
                return {}

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                data = PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif path == "/api/status":
                self.send_json({"scanning": state["scanning"], "progress": state["progress"],
                                "done_msg": state["done_msg"], "groups": groups_payload(state.get("rule", "shortest"))})
            elif path == "/api/verify-status":
                self.send_json({"verifying": state["verifying"], "progress": state["progress"],
                                "msg": state["verify_msg"]})
            elif path == "/api/report.csv":
                import io
                buf = io.StringIO()
                # 复用 export_report 的格式写到临时文件再读回
                tmp = os.path.join(os.path.expanduser("~/Desktop"), "重复文件报告_duplicate_report.csv")
                export_report(state["groups"], tmp, state.get("rule", "shortest"))
                data = open(tmp, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=duplicate_report.csv")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404); self.end_headers()

        def do_POST(self):
            path = urlparse(self.path).path
            body = self.read_json()
            if path == "/api/choose":
                try:
                    r = subprocess.run(
                        ["osascript", "-e", 'POSIX path of (choose folder with prompt "选要扫描的文件夹或硬盘 / Choose folder or drive")'],
                        capture_output=True, text=True, timeout=300)
                    chosen = r.stdout.strip().rstrip("/") or None
                    if chosen == "":
                        chosen = None
                    self.send_json({"path": chosen})
                except Exception as e:
                    self.send_json({"path": None, "error": repr(e)})
            elif path in ("/api/reveal", "/api/open"):
                target = body.get("path") or ""
                try:
                    if not os.path.exists(target):
                        self.send_json({"ok": False, "error": "文件不存在 / Not found: " + target}); return
                    if path == "/api/reveal":
                        # 在访达里打开所在文件夹并选中该文件
                        subprocess.Popen(["open", "-R", target])
                    else:
                        subprocess.Popen(["open", target])
                    self.send_json({"ok": True})
                except Exception as e:
                    self.send_json({"ok": False, "error": repr(e)})
            elif path == "/api/scan":
                if state["scanning"]:
                    self.send_json({"ok": False}); return
                roots = body.get("folders") or []
                min_bytes = int(float(body.get("min_mb") or 0) * 1024 * 1024)
                state["rule"] = body.get("rule") or "shortest"
                state["cancel"].clear()
                state["scanning"] = True
                state["progress"] = "正在扫描… Scanning… " + "; ".join(roots)
                state["done_msg"] = ""

                def work():
                    last = [0.0]
                    def prog(count, p, total=None):
                        now = time.time()
                        if now - last[0] < 0.3:
                            return
                        last[0] = now
                        state["progress"] = f"{'正在计算指纹确认 Verifying' if total else '正在扫描 Scanning'} {count} … {p}"
                    try:
                        groups, errors = find_duplicates(roots, min_bytes, state["cancel"], prog)
                        state["groups"] = groups
                        if state["cancel"].is_set():
                            state["done_msg"] = "已取消。Cancelled."
                        elif groups:
                            extra = sum(len(g["files"]) - 1 for g in groups)
                            reclaim = sum(g["size"] * (len(g["files"]) - 1) for g in groups)
                            state["done_msg"] = (f"扫描完成：{len(groups)} 组重复，{extra} 个多余副本，可腾出 {human_size(reclaim)}。"
                                                 f" Done: {len(groups)} groups, {extra} extra copies, {human_size(reclaim)} reclaimable.")
                        else:
                            state["done_msg"] = "扫描完成：没有发现重复文件。Done: no duplicates found."
                        if errors:
                            state["done_msg"] += f" 跳过读不了的文件 {len(errors)} 个。"
                    except Exception as e:
                        state["done_msg"] = "出错了 Error: " + repr(e)
                    finally:
                        state["scanning"] = False
                        state["progress"] = ""
                threading.Thread(target=work, daemon=True).start()
                self.send_json({"ok": True})
            elif path == "/api/cancel":
                state["cancel"].set()
                self.send_json({"ok": True})
            elif path == "/api/autoselect":
                state["rule"] = body.get("rule") or "shortest"
                self.send_json({"groups": groups_payload(state["rule"])})
            elif path == "/api/move":
                paths = body.get("paths") or []
                # 安全拦截：一组全勾不许移
                for g in state["groups"]:
                    gp = {f["path"] for f in g["files"]}
                    if gp and gp.issubset(set(paths)):
                        self.send_json({"error": "有一组文件全被勾上了，一份都不留不行，已拦截。/ A group is fully checked; blocked."})
                        return
                quarantine = default_quarantine()
                total = sum(os.path.getsize(p) for p in paths if os.path.isfile(p))
                # 空间预检：同盘移动不占新空间，只核对跨盘复制需要的空间
                enough, need, free = quarantine_space_check(paths, quarantine)
                if not enough:
                    self.send_json({"error": f"桌面所在盘空间不够：跨盘要复制 {human_size(need)}，只剩 {human_size(free)}，没动任何文件。"})
                    return
                log_path, log, move_errors = move_to_quarantine(paths, quarantine)
                state["last_log"] = log_path
                moved = {i["src"] for i in log}
                for g in state["groups"]:
                    g["files"] = [f for f in g["files"] if f["path"] not in moved]
                state["groups"] = [g for g in state["groups"] if len(g["files"]) > 1]
                msg = (f"已移动 {len(log)} 个文件到隔离区，腾出 {human_size(total)}。"
                       f"隔离区：{quarantine}。确认没问题后过几天自己删隔离区。")
                if move_errors:
                    msg += f" 有 {len(move_errors)} 个文件没移成（已跳过，记录在移动日志里）。"
                self.send_json({"msg": msg,
                                "groups": groups_payload(state.get("rule", "shortest"))})
            elif path == "/api/verify":
                if state["verifying"]:
                    self.send_json({"error": "正在核对中。/ Already verifying."})
                    return
                state["verifying"] = True
                state["verify_msg"] = ""
                def run_verify():
                    try:
                        total, matched, unmatched, dups = verify_quarantine(
                            progress=lambda m: state.__setitem__("progress", m))
                        if total == 0:
                            state["verify_msg"] = "桌面上没有隔离区文件。/ No quarantine files on Desktop."
                        elif not unmatched:
                            state["verify_msg"] = (f"核对完成：隔离区 {total} 个文件，全部能在原盘/桌面找到一模一样的原件，"
                                f"找不到原件 0 个，可以放心删隔离区。隔离区内部重复 {dups} 组。"
                                f" / Verified: all {total} quarantine files have identical originals; safe to delete quarantine.")
                        else:
                            state["verify_msg"] = (f"核对完成：隔离区 {total} 个文件，{matched} 个有原件，"
                                f"{len(unmatched)} 个找不到原件，先别删隔离区！找不到的例如：{unmatched[0]}"
                                f" / {len(unmatched)} files have no original; do NOT delete quarantine yet.")
                    except Exception as e:
                        state["verify_msg"] = f"核对出错：{e} / Verify failed: {e}"
                    finally:
                        state["verifying"] = False
                        state["progress"] = ""
                threading.Thread(target=run_verify, daemon=True).start()
                self.send_json({"msg": "started"})
            elif path == "/api/restore":
                if state["last_log"] and os.path.isfile(state["last_log"]):
                    n = restore_from_log(state["last_log"])
                    self.send_json({"msg": f"已还原 {n} 个文件。Restored {n} files."})
                else:
                    self.send_json({"error": "没有可还原的移动记录。/ Nothing to restore."})
            else:
                self.send_response(404); self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print("重复文件整理工具已启动 / Duplicate Finder running:", url, flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--scan", nargs="+", metavar="DIR", help="命令行扫描（只出报告）/ CLI scan only")
    parser.add_argument("--min-mb", type=float, default=0)
    parser.add_argument("--json", metavar="FILE", help="把结果写成 JSON")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器（App 内嵌窗口用）")
    args = parser.parse_args()
    if args.scan:
        groups, errors = find_duplicates(args.scan, int(args.min_mb * 1024 * 1024))
        extra = sum(len(g["files"]) - 1 for g in groups)
        reclaim = sum(g["size"] * (len(g["files"]) - 1) for g in groups)
        print(f"重复组 Duplicate groups: {len(groups)}")
        print(f"多余副本 Extra copies: {extra}")
        print(f"可腾出 Reclaimable: {human_size(reclaim)}")
        for i, g in enumerate(groups, 1):
            print(f"\n[{i}] 每个 {human_size(g['size'])} x {len(g['files'])}")
            for info in g["files"]:
                print("   ", info["path"])
        if errors:
            print(f"\n跳过 unreadable: {len(errors)}")
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(groups, f, ensure_ascii=False, indent=2)
        return 0
    run_gui(open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
