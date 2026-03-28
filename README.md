# Token Stats 项目

基于 se7en-token-stats skill 的 Token 使用量统计工具

## 功能

- 统计每日 Token 使用量
- 生成可视化报告（HTML 仪表盘）
- 生成日历视图
- 支持命令行和 API 调用
- **Web 界面**：总仪表盘 + 年度/月度/单日日历视图
- **定时任务**：每日 00:30 自动统计昨日用量，智能去重

## 安装

```bash
pip install -e .
```

## 使用方法

### Web 服务器（推荐）

```bash
# 启动 Web 服务器
token-server

# 指定端口
token-server --port 8888

# 不自动打开浏览器
token-server --no-open
```

访问 http://localhost:8080 查看：
- **总览**：汇总统计 + 历史报告列表
- **年度**：12个月份卡片，显示每月总量
- **月度**：日历视图，点击日期查看详情
- **单日**：详细 Token 用量 + 生成报告

### 命令行

```bash
# 生成 Token 统计仪表盘
token-stats

# 生成 Token 日历
token-calendar

# 指定日期范围
token-stats --since 2024-01-01 --until 2024-12-31

# 指定输出文件
token-stats -o ./reports/token-stats.html
```

### 定时任务

```bash
# 设置每日定时任务（每日 00:30 自动执行）
# 智能去重：已统计过的日期不会重复统计
token-schedule --setup

# 立即执行一次日报生成
token-schedule --run-now

# 查看历史报告摘要
token-history --days 7

# 生成指定日期的日报
token-daily --date 2024-01-15

# 移除定时任务
token-schedule --remove
```

定时任务生成的报告保存在当前目录的 `reports/` 文件夹中，包含：
- `token-stats-YYYY-MM-DD.html` - HTML 可视化报告
- `token-stats-YYYY-MM-DD.json` - JSON 摘要数据

### Python API

```python
from token_stats import TokenStats, DailyReporter, StatsServer

# 基础统计
stats = TokenStats()
stats.scan()
daily_stats = stats.get_daily_stats()

# 日报生成器
reporter = DailyReporter()

# 生成昨日报告
report_path = reporter.generate_yesterday_report()

# 生成指定日期报告
from datetime import date
report_path = reporter.generate_report_for_date(date(2024, 1, 15))

# 获取历史记录
history = reporter.get_report_history(days=7)

# 启动 Web 服务器
server = StatsServer(port=8080)
server.start(open_browser=True)
```

## 项目结构

```
token_stats_project/
├── token_stats/          # 主包
│   ├── __init__.py
│   ├── core.py           # 核心统计逻辑
│   ├── dashboard.py      # 仪表盘生成
│   ├── calendar.py       # 日历生成
│   ├── scheduler.py      # 定时任务和日报
│   ├── server.py         # Web 服务器
│   ├── cron_runner.py    # Cron 入口
│   └── cli.py            # 命令行接口
├── reports/              # 生成的报告目录
├── tests/                # 测试
├── examples/             # 示例
├── setup.py
├── requirements.txt
└── README.md
```

## 智能去重机制

定时任务每日 00:30 执行时，会自动检查 `reports/token-stats-YYYY-MM-DD.json` 和 `.html` 文件是否已存在：
- 如果存在：跳过统计，避免重复计算
- 如果不存在：执行统计并生成报告

这样可以确保：
1. 不会重复统计同一日期
2. 可以随时手动刷新某天的报告
3. 支持补录历史日期（手动执行 `token-daily --date YYYY-MM-DD`）
