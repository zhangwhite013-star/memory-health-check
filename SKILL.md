---
name: memory-health-check
description: OpenClaw 记忆系统健康检查工具。扫描 MEMORY.md、每日记忆文件、覆盖率、辅助文件和知识索引，生成带评级的健康报告。适用于定期审计和优化记忆系统。
version: "1.0.0"
env: []
tools:
  - python3: Required. Runs the health check script.
files:
  read:
    - <workspace>/MEMORY.md: Long-term memory file
    - <workspace>/memory/: Daily memory files
    - <workspace>/memory/heartbeat-state.json: Heartbeat state
    - <workspace>/data/knowledge-index.json: Knowledge index
  write:
    - <workspace>/memory/YYYY-MM-DD.md: Today's daily memory
---

# Memory Health Check 🍒

检查 OpenClaw 记忆系统的健康状况，生成带评级的诊断报告。

## 运行

```bash
python3 scripts/memory-health-check.py
```

指定 workspace 路径：

```bash
python3 scripts/memory-health-check.py --workspace /path/to/workspace
```

输出 JSON：

```bash
python3 scripts/memory-health-check.py --workspace /path/to/workspace --json
```

## 检查项目

| 项目 | 说明 |
|------|------|
| MEMORY.md | 大小、更新频率、内容完整性 |
| 每日记忆文件 | 文件数量、最近更新日期、今日文件状态 |
| 覆盖率 | 记忆文件的日历覆盖率，识别缺失时间段 |
| 辅助文件 | heartbeat-state.json、过期临时文件 |
| 知识索引 | knowledge-index.json 状态、文档数量 |

## 评级标准

- 🟢 **健康** — 一切正常
- 🟡 **基本健康，有改进空间** — 有轻微问题
- 🔴 **需要关注** — 存在严重问题（MEMORY.md 超过 30 天未更新、覆盖率低于 30% 等）

## Cron 定时任务示例

每天 08:00 自动检查：

```bash
# 在 OpenClaw cron 中添加
python3 skills/memory-health-check/scripts/memory-health-check.py
```

## 建议修复

报告末尾会附带具体的修复建议，常见操作：

1. **MEMORY.md 过期** → 将近期每日记忆中的重要事件写入 MEMORY.md
2. **覆盖率低** → 养成每天在 `memory/YYYY-MM-DD.md` 中记录的习惯
3. **临时文件** → 清理 `memory/` 下的非 `.md` 文件
