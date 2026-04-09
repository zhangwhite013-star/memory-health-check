#!/usr/bin/env python3
"""OpenClaw Memory System Health Check.

Checks:
1. MEMORY.md (long-term memory) — size, staleness, content
2. Daily memory files — count, recency, coverage
3. Coverage gaps — missing days
4. Auxiliary files — heartbeat-state.json, stale files
5. Knowledge index — doc count, freshness

Outputs a structured JSON report + optional markdown summary.

Usage:
  python3 memory-health-check.py [--workspace /path/to/workspace] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import re
from datetime import datetime, timedelta, timezone

# ── Config ──────────────────────────────────────────────────────
MEMORY_MD_MAX_BYTES = 2500          # threshold for "needs archival"
MEMORY_MD_STALE_DAYS = 14           # "stale" if not updated in N days
DAILY_DIR = "memory"
HEARTBEAT_FILE = "heartbeat-state.json"
KNOWLEDGE_INDEX_JSON = "data/knowledge-index.json"
DAILY_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")

TITLE_RE = re.compile(r"^#\s+(.+?)\s*$")

# ── Helpers ─────────────────────────────────────────────────────

def iso_local(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")

def days_ago(ts: float) -> int:
    return (datetime.now().astimezone().timestamp() - ts) // 86400

def read_title(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for _ in range(30):
                line = f.readline()
                if not line:
                    break
                m = TITLE_RE.match(line)
                if m:
                    return m.group(1).strip()
    except Exception:
        pass
    return ""


# ── Checks ──────────────────────────────────────────────────────

def check_memory_md(workspace: str) -> dict:
    path = os.path.join(workspace, "MEMORY.md")
    if not os.path.exists(path):
        return {"status": "MISSING", "size": 0, "days_since_update": None}
    st = os.stat(path)
    size = st.st_size
    mtime = st.st_mtime
    days = days_ago(mtime)

    status = "OK"
    notes = []
    if size > MEMORY_MD_MAX_BYTES:
        status = "LARGE"
        notes.append(f"超过 {MEMORY_MD_MAX_BYTES} 字节阈值，建议归档")
    if days > MEMORY_MD_STALE_DAYS:
        status = "STALE"
        notes.append(f"已 {int(days)} 天未更新")

    # Read content summary
    content = ""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        pass

    # Count checkpoints
    checkpoints = [l for l in content.split("\n") if "检查点" in l]
    checkpoint_count = len(checkpoints)

    return {
        "status": status,
        "size": size,
        "last_updated": iso_local(mtime),
        "days_since_update": int(days),
        "checkpoint_count": checkpoint_count,
        "notes": notes,
    }


def check_daily_files(workspace: str) -> dict:
    mem_dir = os.path.join(workspace, DAILY_DIR)
    if not os.path.isdir(mem_dir):
        return {"total": 0, "files": [], "latest": None, "today_empty": None}

    files = []
    today = datetime.now().strftime("%Y-%m-%d")
    today_file = os.path.join(mem_dir, f"{today}.md")
    today_exists = os.path.exists(today_file)
    today_content = ""
    if today_exists:
        try:
            with open(today_file, "r", encoding="utf-8", errors="ignore") as f:
                today_content = f.read().strip()
        except Exception:
            pass

    for name in sorted(os.listdir(mem_dir)):
        m = DAILY_FILE_RE.match(name)
        if not m:
            continue
        date_str = m.group(1)
        fpath = os.path.join(mem_dir, name)
        st = os.stat(fpath)
        content = ""
        has_content = False
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read().strip()
                has_content = len(content) > 20  # has real content beyond header
        except Exception:
            pass
        files.append({
            "date": date_str,
            "path": f"{DAILY_DIR}/{name}",
            "size": st.st_size,
            "has_content": has_content,
            "mtime": iso_local(st.st_mtime),
        })

    files.sort(key=lambda x: x["date"], reverse=True)
    latest = files[0]["date"] if files else None

    return {
        "total": len(files),
        "files_with_content": sum(1 for f in files if f["has_content"]),
        "latest": latest,
        "today_exists": today_exists,
        "today_empty": today_exists and not today_content,
        "recent_files": files[:10],
    }


def check_coverage(workspace: str) -> dict:
    """Check for gaps in daily memory files over last N days."""
    mem_dir = os.path.join(workspace, DAILY_DIR)
    if not os.path.isdir(mem_dir):
        return {"coverage_pct": 0, "gaps": [], "window_days": 0}

    # Determine window: from first file to today
    all_dates = set()
    for name in os.listdir(mem_dir):
        m = DAILY_FILE_RE.match(name)
        if m:
            all_dates.add(m.group(1))

    if not all_dates:
        return {"coverage_pct": 0, "gaps": [], "window_days": 0}

    sorted_dates = sorted(all_dates)
    first_date = datetime.strptime(sorted_dates[0], "%Y-%m-%d").date()
    today = datetime.now().date()
    window_days = (today - first_date).days + 1

    gaps = []
    current = first_date
    consecutive_missing = []
    while current <= today:
        date_str = current.strftime("%Y-%m-%d")
        if date_str not in all_dates:
            consecutive_missing.append(date_str)
        else:
            if consecutive_missing:
                if len(consecutive_missing) >= 2:
                    gaps.append({
                        "start": consecutive_missing[0],
                        "end": consecutive_missing[-1],
                        "days": len(consecutive_missing),
                    })
                consecutive_missing = []
        current += timedelta(days=1)
    if consecutive_missing:
        gaps.append({
            "start": consecutive_missing[0],
            "end": consecutive_missing[-1],
            "days": len(consecutive_missing),
        })

    coverage = (len(all_dates) / window_days * 100) if window_days > 0 else 0

    return {
        "first_date": sorted_dates[0],
        "last_date": sorted_dates[-1],
        "window_days": window_days,
        "total_days_present": len(all_dates),
        "coverage_pct": round(coverage, 1),
        "gaps": gaps[:10],  # top 10 gaps
    }


def check_auxiliary(workspace: str) -> dict:
    """Check auxiliary files."""
    issues = []

    # heartbeat-state.json
    hb_path = os.path.join(workspace, DAILY_DIR, HEARTBEAT_FILE)
    if not os.path.exists(hb_path):
        issues.append({"file": HEARTBEAT_FILE, "status": "MISSING", "detail": "心跳状态追踪未启用"})
    else:
        try:
            with open(hb_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            issues.append({"file": HEARTBEAT_FILE, "status": "OK"})
        except Exception as e:
            issues.append({"file": HEARTBEAT_FILE, "status": "ERROR", "detail": str(e)})

    # Stale files in memory dir (not .md, not .json config)
    mem_dir = os.path.join(workspace, DAILY_DIR)
    stale = []
    if os.path.isdir(mem_dir):
        for name in os.listdir(mem_dir):
            if name == HEARTBEAT_FILE:
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext not in (".md",):
                fpath = os.path.join(mem_dir, name)
                st = os.stat(fpath)
                stale.append({
                    "file": f"{DAILY_DIR}/{name}",
                    "size": st.st_size,
                    "age_days": int(days_ago(st.st_mtime)),
                })

    return {"issues": issues, "stale_files": stale}


def check_knowledge_index(workspace: str) -> dict:
    """Check knowledge index status."""
    idx_path = os.path.join(workspace, KNOWLEDGE_INDEX_JSON)
    if not os.path.exists(idx_path):
        return {"status": "MISSING"}

    try:
        with open(idx_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "status": "OK",
            "generated_at": data.get("generatedAt", "unknown"),
            "doc_count": data.get("markdownDocsCount", 0),
        }
    except Exception as e:
        return {"status": "ERROR", "detail": str(e)}


# ── Rating ──────────────────────────────────────────────────────

def compute_rating(report: dict) -> dict:
    issues = []
    rating = "green"

    # MEMORY.md checks
    mem = report["memory_md"]
    if mem["status"] == "MISSING":
        issues.append("MEMORY.md 不存在")
        rating = "red"
    elif mem["status"] == "STALE":
        issues.append(f"MEMORY.md 已 {mem['days_since_update']} 天未更新")
        if mem["days_since_update"] > 30:
            rating = "red"
        elif rating != "red":
            rating = "yellow"

    # Daily files
    daily = report["daily_files"]
    if daily["total"] == 0:
        issues.append("没有每日记忆文件")
        rating = "red"

    # Coverage
    cov = report["coverage"]
    if cov.get("coverage_pct", 0) < 30:
        issues.append(f"覆盖率仅 {cov.get('coverage_pct')}%")
        rating = "red"
    elif cov.get("coverage_pct", 0) < 60:
        issues.append(f"覆盖率 {cov.get('coverage_pct')}%，有改进空间")
        if rating == "green":
            rating = "yellow"

    # Auxiliary
    aux = report["auxiliary"]
    if aux["stale_files"]:
        issues.append(f"{len(aux['stale_files'])} 个临时文件可清理")

    # Recommendations
    recommendations = []
    if mem.get("status") in ("STALE", "LARGE"):
        recommendations.append("更新 MEMORY.md，将近期重要事件写入长期记忆")
    if cov.get("coverage_pct", 0) < 80:
        recommendations.append("提高每日记忆覆盖率，养成每日记录习惯")
    if aux["stale_files"]:
        recommendations.append("清理 memory/ 下的非 .md 临时文件")
    for iss in aux["issues"]:
        if iss.get("status") == "MISSING":
            recommendations.append(f"初始化 {iss['file']} 文件")

    return {
        "rating": rating,
        "rating_label": {"green": "🟢 健康", "yellow": "🟡 基本健康，有改进空间", "red": "🔴 需要关注"}.get(rating, "❓"),
        "issues": issues,
        "recommendations": recommendations,
    }


# ── Main ────────────────────────────────────────────────────────

def build_report(workspace: str) -> dict:
    report = {
        "timestamp": iso_local(datetime.now().astimezone().timestamp()),
        "workspace": workspace,
        "memory_md": check_memory_md(workspace),
        "daily_files": check_daily_files(workspace),
        "coverage": check_coverage(workspace),
        "auxiliary": check_auxiliary(workspace),
        "knowledge_index": check_knowledge_index(workspace),
    }
    report["health_rating"] = compute_rating(report)
    return report


def render_markdown(report: dict) -> str:
    r = report["health_rating"]
    mem = report["memory_md"]
    daily = report["daily_files"]
    cov = report["coverage"]
    aux = report["auxiliary"]
    ki = report["knowledge_index"]

    ts = report["timestamp"]
    lines = [
        f"# 🍒 记忆系统健康检查报告 — {ts[:10]}",
        "",
        f"## 综合评级：{r['rating_label']}",
        "",
        "### 1. MEMORY.md（长期记忆）",
        "",
        f"- 状态：{'✅ 正常' if mem['status'] == 'OK' else '⚠️ ' + mem['status']}",
        f"- 大小：{mem.get('size', 0)} 字节",
    ]
    if mem.get("last_updated"):
        lines.append(f"- 最后更新：{mem['last_updated']}（{'⚠️ 已 ' + str(mem['days_since_update']) + ' 天未更新' if mem.get('days_since_update', 0) > 14 else '✅ 近期'}）")
    if mem.get("notes"):
        for note in mem["notes"]:
            lines.append(f"- 建议：{note}")

    lines += [
        "",
        "### 2. 每日记忆文件",
        "",
        f"- 文件总数：{daily['total']} 个",
        f"- 有内容的文件：{daily['files_with_content']} 个",
        f"- 最近日期：{daily['latest'] or '无'}",
        f"- 今日文件：{'✅ 已存在' if daily.get('today_exists') else '❌ 不存在'}",
    ]
    if daily.get("today_empty"):
        lines.append("- 今日文件为空，等待填充")

    lines += [
        "",
        "### 3. 覆盖情况",
        "",
        f"- 时间窗口：{cov.get('first_date', '?')} 至 {cov.get('last_date', '?')}（{cov.get('window_days', 0)} 天）",
        f"- 覆盖率：{cov.get('coverage_pct', 0)}%",
    ]
    if cov.get("gaps"):
        lines.append("- 主要缺口：")
        for g in cov["gaps"][:5]:
            lines.append(f"  - {g['start']} ~ {g['end']}（{g['days']} 天）")

    lines += [
        "",
        "### 4. 辅助文件",
        "",
    ]
    for iss in aux["issues"]:
        icon = "✅" if iss["status"] == "OK" else "❌"
        lines.append(f"- {iss['file']}：{icon} {iss.get('detail', iss['status'])}")
    if aux["stale_files"]:
        lines.append(f"- 临时文件：{len(aux['stale_files'])} 个（建议清理）")
        for sf in aux["stale_files"][:5]:
            lines.append(f"  - `{sf['file']}`（{sf['age_days']} 天前，{sf['size']} 字节）")

    lines += [
        "",
        "### 5. 知识索引",
        "",
        f"- 状态：{'✅ 正常' if ki.get('status') == 'OK' else '❌ ' + ki.get('status', '未知')}",
    ]
    if ki.get("status") == "OK":
        lines.append(f"- 文档总数：{ki.get('doc_count', 0)} 个")
        lines.append(f"- 最近生成：{ki.get('generated_at', '?')}")

    if r["issues"]:
        lines += [
            "",
            "───",
            "",
            "## 主要问题",
            "",
        ]
        for i, issue in enumerate(r["issues"], 1):
            lines.append(f"{i}. {issue}")

    if r["recommendations"]:
        lines += [
            "",
            "## 建议操作",
            "",
        ]
        for i, rec in enumerate(r["recommendations"], 1):
            lines.append(f"{i}. {rec}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="OpenClaw Memory System Health Check")
    parser.add_argument("--workspace", default=None, help="Workspace root path (default: auto-detect)")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of markdown")
    args = parser.parse_args()

    if args.workspace:
        workspace = os.path.abspath(args.workspace)
    else:
        # Auto-detect: walk up from script location
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # scripts/ → skills/memory-health-check/ → workspace
        workspace = os.path.abspath(os.path.join(script_dir, "..", ".."))
        if not os.path.isdir(os.path.join(workspace, "memory")):
            # fallback: try parent
            workspace = os.path.dirname(workspace)

    if not os.path.isdir(workspace):
        print(f"Error: workspace not found: {workspace}", file=sys.stderr)
        sys.exit(1)

    report = build_report(workspace)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(report))


if __name__ == "__main__":
    main()
