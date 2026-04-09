# 🍒 OpenClaw Memory Health Check

OpenClaw 记忆系统健康检查工具。扫描 MEMORY.md、每日记忆文件、覆盖率、辅助文件和知识索引，生成带评级的健康报告。

## 功能

- **MEMORY.md 检查** — 大小、更新频率、内容完整性
- **每日记忆文件** — 文件数量、最近日期、今日状态
- **覆盖率分析** — 日历覆盖率 + 缺失时间段识别
- **辅助文件** — heartbeat-state.json、过期临时文件检测
- **知识索引** — 文档数、最后更新时间
- **评级系统** — 🟢 健康 / 🟡 有改进空间 / 🔴 需要关注

## 安装

将 `scripts/memory-health-check.py` 放到你的 OpenClaw workspace 中即可。

## 使用

```bash
# 基本用法（自动检测 workspace）
python3 scripts/memory-health-check.py

# 指定 workspace 路径
python3 scripts/memory-health-check.py --workspace /path/to/workspace

# 输出 JSON 格式
python3 scripts/memory-health-check.py --json
```

## 评级标准

| 评级 | 条件 |
|------|------|
| 🟢 健康 | 一切正常 |
| 🟡 基本健康，有改进空间 | 有轻微问题（覆盖率 < 80%，少量临时文件等） |
| 🔴 需要关注 | MEMORY.md 超过 30 天未更新、覆盖率低于 30% 等 |

## 集成 OpenClaw

### 作为 Skill

将本项目克隆到 workspace 的 `skills/` 目录下：

```bash
cd ~/.openclaw/workspace/skills
git clone https://github.com/zhangwhite013-star/memory-health-check.git
```

### 作为 Cron 定时任务

每天自动检查：

```
0 8 * * * → python3 skills/memory-health-check/scripts/memory-health-check.py
```

## 许可

MIT
