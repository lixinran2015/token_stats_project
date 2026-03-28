# CLAUDE.md

本文档为 Claude Code (claude.ai/code) 提供本仓库的开发指导。

## 开发命令

```bash
# 安装
pip install -e .

# Web 服务器（推荐）
token-server                    # 启动 http://localhost:8080
token-server --port 8888        # 指定端口

# CLI 命令
token-stats                     # 生成仪表盘
token-calendar                  # 生成日历
token-stats --since 2024-01-01 --until 2024-12-31

# 定时任务
token-schedule --setup          # 设置每日 00:30 定时任务（智能去重）
token-schedule --run-now        # 立即执行一次
token-history --days 7          # 查看历史

# 测试
python -m pytest tests/
```

## 架构

扫描 `~/.claude/projects/**/*.jsonl` 生成 Token 统计报告。

### 核心组件

| 文件 | 职责 |
|------|------|
| `core.py` | `TokenStats` 扫描 JSONL，返回 `TokenRecord` 列表 |
| `dashboard.py` | `DashboardGenerator` 生成 HTML 仪表盘（Chart.js） |
| `calendar.py` | `CalendarGenerator` 生成月历视图 |
| `scheduler.py` | `DailyReporter` 生成日报；`run_daily_job()` 智能去重 |
| `server.py` | `StatsServer` Web 服务器 + REST API + 前端页面 |
| `cli.py` | Click 命令入口 |

### 数据流

1. `TokenStats.scan(since, until)` → 扫描 JSONL → `List[TokenRecord]`
2. `TokenStats.get_daily_stats()` → 按日聚合
3. `DashboardGenerator.generate()` → 渲染 HTML
4. `DailyReporter.generate_report_for_date()` → `./reports/token-stats-YYYY-MM-DD.{html,json}`
5. `StatsServer` → REST API → 前端展示

### 智能去重

定时任务 `run_daily_job()` 执行前检查 `reports/token-stats-YYYY-MM-DD.json` 是否存在：
- 存在 → 跳过
- 不存在 → 生成报告

### 依赖

- `click>=8.0`
- 核心功能使用标准库
