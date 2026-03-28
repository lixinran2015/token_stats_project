"""前端服务器 - 提供 Web 界面查看 Token 统计"""

import json
import http.server
import socketserver
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

from .core import TokenStats
from .dashboard import DashboardGenerator
from .scheduler import DailyReporter


class StatsServer:
    """Token 统计 Web 服务器"""

    def __init__(self, port: int = 8080, projects_dir: Optional[Path] = None):
        self.port = port
        self.projects_dir = projects_dir
        self.reports_dir = Path.cwd() / "reports"
        self.stats = TokenStats(projects_dir)

    def start(self, open_browser: bool = True):
        """启动服务器"""
        handler = self._create_handler()

        with socketserver.TCPServer(("", self.port), handler) as httpd:
            print(f"服务器启动: http://localhost:{self.port}")
            if open_browser:
                webbrowser.open(f"http://localhost:{self.port}")
            httpd.serve_forever()

    def _create_handler(self):
        """创建 HTTP 请求处理器"""
        reports_dir = self.reports_dir
        stats = self.stats

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                if path == "/":
                    self._serve_dashboard()
                elif path == "/api/summary":
                    self._serve_summary()
                elif path == "/api/daily":
                    self._serve_daily(query)
                elif path == "/api/monthly":
                    self._serve_monthly(query)
                elif path == "/api/yearly":
                    self._serve_yearly(query)
                elif path == "/api/calendar":
                    self._serve_calendar(query)
                elif path.startswith("/reports/"):
                    self._serve_report_file(path[9:])
                else:
                    self.send_error(404)

            def do_POST(self):
                parsed = urlparse(self.path)

                if parsed.path == "/api/refresh":
                    self._handle_refresh()
                elif parsed.path == "/api/generate":
                    self._handle_generate()
                else:
                    self.send_error(404)

            def _serve_dashboard(self):
                """服务主页面"""
                html = self._generate_html()
                self._send_html(html)

            def _serve_summary(self):
                """API: 汇总数据"""
                # 扫描所有历史数据
                stats.scan()
                summary = stats.get_summary()

                # 转换 date 对象为字符串
                if summary.get("date_range"):
                    summary["date_range"] = [
                        summary["date_range"][0].isoformat(),
                        summary["date_range"][1].isoformat()
                    ]

                # 读取已生成的报告列表
                reports = []
                if reports_dir.exists():
                    for f in sorted(reports_dir.glob("token-stats-*.json"), reverse=True):
                        date_str = f.stem.replace("token-stats-", "")
                        with open(f, "r") as fp:
                            data = json.load(fp)
                            reports.append({
                                "date": date_str,
                                "summary": data.get("summary", {})
                            })

                result = {
                    "overall": summary,
                    "reports": reports,
                    "total_reports": len(reports)
                }
                self._send_json(result)

            def _serve_daily(self, query):
                """API: 单日数据"""
                date_str = query.get("date", [date.today().isoformat()])[0]
                target_date = datetime.strptime(date_str, "%Y-%m-%d").date()

                # 先尝试读取已生成的报告
                report_file = reports_dir / f"token-stats-{date_str}.json"
                if report_file.exists():
                    with open(report_file, "r") as f:
                        report_data = json.load(f)
                        # 转换为前端期望的格式
                        summary = report_data.get("summary", {})
                        breakdown = report_data.get("breakdown", {})
                        result = {
                            "date": date_str,
                            "data": {
                                "input": breakdown.get("input", 0),
                                "cache_write": breakdown.get("cache_write", 0),
                                "cache_read": breakdown.get("cache_read", 0),
                                "output": breakdown.get("output", 0),
                                "total": summary.get("total_tokens", 0),
                                "sessions": summary.get("sessions", 0),
                                "messages": summary.get("messages", 0)
                            }
                        }
                        self._send_json(result)
                    return

                # 否则实时统计
                stats.scan(since=target_date, until=target_date)
                daily = stats.get_daily_stats()

                if target_date in daily:
                    d = daily[target_date]
                    result = {
                        "date": date_str,
                        "data": {
                            "input": d.get("input", 0),
                            "cache_write": d.get("cache_write", 0),
                            "cache_read": d.get("cache_read", 0),
                            "output": d.get("output", 0),
                            "total": d.get("total", 0),
                            "sessions": d.get("sessions", 0),
                            "messages": d.get("messages", 0)
                        }
                    }
                else:
                    result = {"date": date_str, "data": None}

                self._send_json(result)

            def _serve_monthly(self, query):
                """API: 月度数据"""
                month_str = query.get("month", [date.today().strftime("%Y-%m")])[0]
                year, month = map(int, month_str.split("-"))

                # 计算月份起止日期
                start = date(year, month, 1)
                if month == 12:
                    end = date(year + 1, 1, 1) - timedelta(days=1)
                else:
                    end = date(year, month + 1, 1) - timedelta(days=1)

                # 收集该月所有已生成报告
                days = []
                total_tokens = 0

                for day in range(1, end.day + 1):
                    d = date(year, month, day)
                    date_str = d.isoformat()
                    report_file = reports_dir / f"token-stats-{date_str}.json"

                    if report_file.exists():
                        with open(report_file, "r") as f:
                            data = json.load(f)
                            days.append({
                                "date": date_str,
                                "total": data["summary"]["total_tokens"],
                                "sessions": data["summary"]["sessions"],
                                "messages": data["summary"]["messages"]
                            })
                            total_tokens += data["summary"]["total_tokens"]
                    else:
                        days.append({"date": date_str, "total": 0, "sessions": 0, "messages": 0})

                result = {
                    "month": month_str,
                    "days": days,
                    "total_tokens": total_tokens,
                    "active_days": len([d for d in days if d["total"] > 0])
                }
                self._send_json(result)

            def _serve_yearly(self, query):
                """API: 年度数据"""
                year_str = query.get("year", [str(date.today().year)])[0]
                year = int(year_str)

                # 收集该年所有月份数据
                months = []
                yearly_total = 0

                for month in range(1, 13):
                    month_str = f"{year}-{month:02d}"

                    # 检查该月是否有报告
                    month_total = 0
                    month_days = 0

                    for report_file in reports_dir.glob(f"token-stats-{year}-{month:02d}-*.json"):
                        with open(report_file, "r") as f:
                            data = json.load(f)
                            month_total += data["summary"]["total_tokens"]
                            month_days += 1

                    months.append({
                        "month": month_str,
                        "total": month_total,
                        "days": month_days
                    })
                    yearly_total += month_total

                result = {
                    "year": year,
                    "months": months,
                    "total_tokens": yearly_total,
                    "active_months": len([m for m in months if m["total"] > 0])
                }
                self._send_json(result)

            def _serve_calendar(self, query):
                """API: 日历数据（用于月历视图）"""
                month_str = query.get("month", [date.today().strftime("%Y-%m")])[0]

                # 复用 monthly API 逻辑
                self._serve_monthly({"month": [month_str]})

            def _serve_report_file(self, filename):
                """服务报告文件"""
                file_path = reports_dir / filename
                if file_path.exists() and file_path.suffix in [".html", ".json"]:
                    content_type = "text/html" if file_path.suffix == ".html" else "application/json"
                    with open(file_path, "r") as f:
                        content = f.read()
                    self._send_response(content, content_type)
                else:
                    self.send_error(404)

            def _handle_refresh(self):
                """处理刷新请求"""
                content_length = int(self.headers.get('Content-Length', 0))
                post_data = self.rfile.read(content_length).decode('utf-8')
                params = parse_qs(post_data)

                target_date = params.get('date', [date.today().isoformat()])[0]

                # 重新生成指定日期的报告
                reporter = DailyReporter(output_dir=reports_dir, projects_dir=stats.projects_dir)
                from datetime import date as dt_date
                report_path = reporter.generate_report_for_date(
                    dt_date.fromisoformat(target_date)
                )

                if report_path:
                    self._send_json({"success": True, "path": report_path})
                else:
                    self._send_json({"success": False, "error": "无数据"})

            def _handle_generate(self):
                """处理生成请求（用于定时任务）"""
                content_length = int(self.headers.get('Content-Length', 0))
                post_data = self.rfile.read(content_length).decode('utf-8')
                params = parse_qs(post_data)

                target_date = params.get('date', [(date.today() - timedelta(days=1)).isoformat()])[0]

                # 检查是否已存在
                report_file = reports_dir / f"token-stats-{target_date}.json"
                if report_file.exists():
                    self._send_json({"success": True, "skipped": True, "reason": "已存在"})
                    return

                # 生成报告
                reporter = DailyReporter(output_dir=reports_dir, projects_dir=stats.projects_dir)
                from datetime import date as dt_date
                report_path = reporter.generate_report_for_date(
                    dt_date.fromisoformat(target_date)
                )

                if report_path:
                    self._send_json({"success": True, "path": report_path})
                else:
                    self._send_json({"success": False, "error": "无数据"})

            def _send_html(self, content):
                self._send_response(content, "text/html; charset=utf-8")

            def _send_json(self, data):
                """发送 JSON 响应，自动处理 date/datetime 对象"""
                def json_serial(obj):
                    """JSON 序列化辅助函数"""
                    if isinstance(obj, (datetime, date)):
                        return obj.isoformat()
                    raise TypeError(f"Type {type(obj)} not serializable")

                json_str = json.dumps(data, ensure_ascii=False, default=json_serial)
                self._send_response(json_str, "application/json")

            def _send_response(self, content, content_type):
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", len(content.encode('utf-8')))
                self.end_headers()
                self.wfile.write(content.encode('utf-8'))

            def log_message(self, format, *args):
                """自定义日志格式"""
                print(f"[{datetime.now()}] {args[0]}")

            def _generate_html(self):
                """生成前端页面"""
                return WEB_UI_HTML

        return Handler


# 前端页面 HTML
WEB_UI_HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Token Stats 仪表盘</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<style>
  :root {
    --bg: #faf8f6;
    --card: #ffffff;
    --text: #1a1a1a;
    --text-secondary: #6b6560;
    --text-tertiary: #a09890;
    --border: #eee9e4;
    --accent: #e07850;
    --accent-light: #f5c8b4;
    --accent-bg: #fef3ee;
    --blue: #5b8fd9;
    --green: #6bbf7a;
    --purple: #9b7fd4;
    --shadow: 0 1px 3px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.03);
    --shadow-hover: 0 2px 8px rgba(0,0,0,0.06), 0 8px 24px rgba(0,0,0,0.05);
    --radius: 16px;
    --radius-sm: 10px;
  }

  * { margin: 0; padding: 0; box-sizing: border-box; }

  body {
    font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Inter', 'Segoe UI', sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }

  .container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 24px;
  }

  /* Header */
  .header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 24px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border);
  }

  .header h1 {
    font-size: 24px;
    font-weight: 700;
  }

  .nav-tabs {
    display: flex;
    gap: 8px;
  }

  .nav-tab {
    padding: 8px 16px;
    border-radius: 20px;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    border: 1.5px solid var(--border);
    background: var(--card);
    color: var(--text-secondary);
    transition: all 0.2s ease;
  }

  .nav-tab:hover {
    border-color: var(--accent-light);
    color: var(--accent);
  }

  .nav-tab.active {
    background: var(--accent);
    color: white;
    border-color: var(--accent);
  }

  /* Stats Cards */
  .stats-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin-bottom: 24px;
  }

  .stat-card {
    background: var(--card);
    border-radius: var(--radius);
    padding: 20px;
    box-shadow: var(--shadow);
  }

  .stat-card.primary {
    background: var(--accent);
    color: white;
  }

  .stat-card .label {
    font-size: 12px;
    color: var(--text-tertiary);
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 8px;
  }

  .stat-card.primary .label {
    color: rgba(255,255,255,0.75);
  }

  .stat-card .value {
    font-size: 24px;
    font-weight: 700;
  }

  /* Content Sections */
  .section {
    display: none;
    background: var(--card);
    border-radius: var(--radius);
    padding: 24px;
    box-shadow: var(--shadow);
    margin-bottom: 24px;
  }

  .section.active {
    display: block;
  }

  .section-title {
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 16px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  /* Calendar Grid */
  .calendar-nav {
    display: flex;
    gap: 8px;
    align-items: center;
  }

  .calendar-nav button {
    padding: 6px 12px;
    border: 1px solid var(--border);
    background: var(--card);
    border-radius: var(--radius-sm);
    cursor: pointer;
    font-size: 14px;
  }

  .calendar-nav button:hover {
    border-color: var(--accent);
    color: var(--accent);
  }

  .calendar-grid {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 8px;
  }

  .weekday-header {
    text-align: center;
    font-size: 12px;
    font-weight: 600;
    color: var(--text-tertiary);
    padding: 8px 0;
    text-transform: uppercase;
  }

  .calendar-day {
    aspect-ratio: 1;
    border-radius: var(--radius-sm);
    padding: 8px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    transition: all 0.2s;
    border: 2px solid transparent;
  }

  .calendar-day:hover {
    border-color: var(--accent-light);
  }

  .calendar-day.has-data {
    background: var(--accent-bg);
  }

  .calendar-day.selected {
    border-color: var(--accent);
  }

  .calendar-day .day-num {
    font-size: 14px;
    font-weight: 600;
    margin-bottom: 4px;
  }

  .calendar-day .day-value {
    font-size: 11px;
    color: var(--accent);
    font-weight: 600;
  }

  .calendar-day.empty {
    background: transparent;
    cursor: default;
  }

  /* Year Grid */
  .year-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
  }

  .month-card {
    background: var(--bg);
    border-radius: var(--radius-sm);
    padding: 16px;
    cursor: pointer;
    transition: all 0.2s;
  }

  .month-card:hover {
    background: var(--accent-bg);
  }

  .month-card .month-name {
    font-size: 16px;
    font-weight: 600;
    margin-bottom: 8px;
  }

  .month-card .month-value {
    font-size: 20px;
    font-weight: 700;
    color: var(--accent);
  }

  .month-card .month-detail {
    font-size: 12px;
    color: var(--text-tertiary);
    margin-top: 4px;
  }

  /* Report List */
  .report-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .report-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 12px 16px;
    background: var(--bg);
    border-radius: var(--radius-sm);
    cursor: pointer;
    transition: all 0.2s;
  }

  .report-item:hover {
    background: var(--accent-bg);
  }

  .report-item .date {
    font-weight: 500;
  }

  .report-item .stats {
    font-size: 14px;
    color: var(--text-secondary);
  }

  .report-item .actions {
    display: flex;
    gap: 8px;
  }

  .btn {
    padding: 6px 12px;
    border-radius: var(--radius-sm);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    border: none;
    transition: all 0.2s;
  }

  .btn-primary {
    background: var(--accent);
    color: white;
  }

  .btn-secondary {
    background: var(--border);
    color: var(--text);
  }

  .btn:hover {
    opacity: 0.8;
  }

  /* Daily Detail */
  .daily-detail {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-top: 16px;
  }

  .detail-card {
    background: var(--bg);
    border-radius: var(--radius-sm);
    padding: 16px;
  }

  .detail-card h3 {
    font-size: 14px;
    color: var(--text-tertiary);
    margin-bottom: 12px;
    text-transform: uppercase;
  }

  .detail-item {
    display: flex;
    justify-content: space-between;
    padding: 8px 0;
    border-bottom: 1px solid var(--border);
  }

  .detail-item:last-child {
    border-bottom: none;
  }

  /* Responsive */
  @media (max-width: 768px) {
    .stats-grid { grid-template-columns: repeat(2, 1fr); }
    .year-grid { grid-template-columns: repeat(2, 1fr); }
    .daily-detail { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<div class="container">
  <div class="header">
    <h1>📊 Token Stats</h1>
    <div class="nav-tabs">
      <button class="nav-tab active" onclick="showSection('overview')">总览</button>
      <button class="nav-tab" onclick="showSection('yearly')">年度</button>
      <button class="nav-tab" onclick="showSection('monthly')">月度</button>
      <button class="nav-tab" onclick="showSection('daily')">单日</button>
    </div>
  </div>

  <!-- Overview Section -->
  <div id="overview" class="section active">
    <div class="stats-grid">
      <div class="stat-card primary">
        <div class="label">总 Token 数</div>
        <div class="value" id="totalTokens">-</div>
      </div>
      <div class="stat-card">
        <div class="label">已统计天数</div>
        <div class="value" id="totalDays">-</div>
      </div>
      <div class="stat-card">
        <div class="label">总会话数</div>
        <div class="value" id="totalSessions">-</div>
      </div>
      <div class="stat-card">
        <div class="label">总消息数</div>
        <div class="value" id="totalMessages">-</div>
      </div>
    </div>

    <div class="section">
      <div class="section-title">
        <span>历史报告</span>
        <button class="btn btn-primary" onclick="refreshLatest()">刷新昨日</button>
      </div>
      <div class="report-list" id="reportList">
        <div class="report-item">加载中...</div>
      </div>
    </div>
  </div>

  <!-- Yearly Section -->
  <div id="yearly" class="section">
    <div class="section-title">
      <span id="yearTitle">2026年</span>
      <div class="calendar-nav">
        <button onclick="changeYear(-1)">← 上一年</button>
        <button onclick="changeYear(1)">下一年 →</button>
      </div>
    </div>
    <div class="year-grid" id="yearGrid">
      <!-- 月份卡片 -->
    </div>
  </div>

  <!-- Monthly Section -->
  <div id="monthly" class="section">
    <div class="section-title">
      <span id="monthTitle">2026年3月</span>
      <div class="calendar-nav">
        <button onclick="changeMonth(-1)">← 上月</button>
        <button onclick="goToToday()">今天</button>
        <button onclick="changeMonth(1)">下月 →</button>
      </div>
    </div>
    <div class="calendar-grid" id="monthGrid">
      <!-- 日历格子 -->
    </div>
  </div>

  <!-- Daily Section -->
  <div id="daily" class="section">
    <div class="section-title">
      <span id="dailyTitle">单日详情</span>
      <div class="calendar-nav">
        <input type="date" id="datePicker" onchange="loadDaily(this.value)">
        <button class="btn btn-primary" onclick="generateDaily()">生成报告</button>
      </div>
    </div>
    <div id="dailyContent">
      <div class="daily-detail">
        <div class="detail-card">
          <h3>Token 用量</h3>
          <div id="tokenBreakdown">
            <div class="detail-item"><span>输入</span><span>-</span></div>
            <div class="detail-item"><span>缓存写入</span><span>-</span></div>
            <div class="detail-item"><span>缓存读取</span><span>-</span></div>
            <div class="detail-item"><span>输出</span><span>-</span></div>
          </div>
        </div>
        <div class="detail-card">
          <h3>统计信息</h3>
          <div id="dailyStats">
            <div class="detail-item"><span>总会话</span><span>-</span></div>
            <div class="detail-item"><span>总消息</span><span>-</span></div>
            <div class="detail-item"><span>报告状态</span><span>-</span></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
let currentYear = new Date().getFullYear();
let currentMonth = new Date();
let currentView = 'overview';

// 格式化数字
function fmt(n) {
  if (n >= 1e8) return (n/1e8).toFixed(2) + '亿';
  if (n >= 1e4) return (n/1e4).toFixed(1) + '万';
  return n.toLocaleString();
}

// 切换页面
function showSection(name) {
  document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.getElementById(name).classList.add('active');
  event.target.classList.add('active');
  currentView = name;

  if (name === 'overview') loadOverview();
  else if (name === 'yearly') loadYearly();
  else if (name === 'monthly') loadMonthly();
  else if (name === 'daily') loadDaily(new Date().toISOString().split('T')[0]);
}

// 加载总览
async function loadOverview() {
  const res = await fetch('/api/summary');
  const data = await res.json();

  if (data.overall) {
    document.getElementById('totalTokens').textContent = fmt(data.overall.grand_total || 0);
    document.getElementById('totalDays').textContent = data.total_reports;
    document.getElementById('totalSessions').textContent = data.overall.sessions || 0;
    document.getElementById('totalMessages').textContent = fmt(data.overall.messages || 0);
  }

  // 渲染报告列表
  const listEl = document.getElementById('reportList');
  if (data.reports && data.reports.length > 0) {
    listEl.innerHTML = data.reports.map(r => `
      <div class="report-item" onclick="viewReport('${r.date}')">
        <span class="date">${r.date}</span>
        <span class="stats">${fmt(r.summary.total_tokens)} tokens | ${r.summary.sessions} 会话</span>
        <div class="actions">
          <button class="btn btn-secondary" onclick="event.stopPropagation(); viewReport('${r.date}')">查看</button>
        </div>
      </div>
    `).join('');
  } else {
    listEl.innerHTML = '<div class="report-item">暂无报告</div>';
  }
}

// 加载年度视图
async function loadYearly() {
  document.getElementById('yearTitle').textContent = currentYear + '年';
  const res = await fetch(`/api/yearly?year=${currentYear}`);
  const data = await res.json();

  const grid = document.getElementById('yearGrid');
  const monthNames = ['一月', '二月', '三月', '四月', '五月', '六月', '七月', '八月', '九月', '十月', '十一月', '十二月'];

  grid.innerHTML = data.months.map((m, i) => `
    <div class="month-card" onclick="viewMonth('${m.month}')">
      <div class="month-name">${monthNames[i]}</div>
      <div class="month-value">${fmt(m.total)}</div>
      <div class="month-detail">${m.days} 天有数据</div>
    </div>
  `).join('');
}

// 加载月度视图
async function loadMonthly() {
  const year = currentMonth.getFullYear();
  const month = String(currentMonth.getMonth() + 1).padStart(2, '0');
  const monthStr = `${year}-${month}`;

  document.getElementById('monthTitle').textContent = `${year}年${month}月`;

  const res = await fetch(`/api/monthly?month=${monthStr}`);
  const data = await res.json();

  // 渲染日历头部
  const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  let html = weekdays.map(d => `<div class="weekday-header">${d}</div>`).join('');

  // 计算月份第一天是周几
  const firstDay = new Date(year, currentMonth.getMonth(), 1).getDay();
  const offset = firstDay === 0 ? 6 : firstDay - 1;

  // 空白格子
  for (let i = 0; i < offset; i++) {
    html += '<div class="calendar-day empty"></div>';
  }

  // 日期格子
  data.days.forEach(day => {
    const hasData = day.total > 0;
    html += `
      <div class="calendar-day ${hasData ? 'has-data' : ''}" onclick="viewDaily('${day.date}')">
        <div class="day-num">${day.date.split('-')[2]}</div>
        ${hasData ? `<div class="day-value">${fmt(day.total)}</div>` : ''}
      </div>
    `;
  });

  document.getElementById('monthGrid').innerHTML = html;
}

// 加载单日详情
async function loadDaily(dateStr) {
  document.getElementById('datePicker').value = dateStr;
  document.getElementById('dailyTitle').textContent = dateStr + ' 详情';

  const res = await fetch(`/api/daily?date=${dateStr}`);
  const data = await res.json();

  if (data.data) {
    const d = data.data;
    document.getElementById('tokenBreakdown').innerHTML = `
      <div class="detail-item"><span>输入</span><span>${fmt(d.input)}</span></div>
      <div class="detail-item"><span>缓存写入</span><span>${fmt(d.cache_write)}</span></div>
      <div class="detail-item"><span>缓存读取</span><span>${fmt(d.cache_read)}</span></div>
      <div class="detail-item"><span>输出</span><span>${fmt(d.output)}</span></div>
      <div class="detail-item" style="font-weight:600;margin-top:8px;border-top:2px solid var(--border)">
        <span>总计</span><span>${fmt(d.total)}</span>
      </div>
    `;
    document.getElementById('dailyStats').innerHTML = `
      <div class="detail-item"><span>总会话</span><span>${d.sessions}</span></div>
      <div class="detail-item"><span>总消息</span><span>${d.messages}</span></div>
      <div class="detail-item"><span>报告状态</span><span style="color:var(--green)">✓ 已生成</span></div>
    `;
  } else {
    document.getElementById('tokenBreakdown').innerHTML = `
      <div class="detail-item"><span>状态</span><span>暂无数据</span></div>
    `;
    document.getElementById('dailyStats').innerHTML = `
      <div class="detail-item"><span>报告状态</span><span style="color:var(--text-tertiary)">未生成</span></div>
    `;
  }
}

// 导航功能
function changeYear(delta) {
  currentYear += delta;
  loadYearly();
}

function changeMonth(delta) {
  currentMonth.setMonth(currentMonth.getMonth() + delta);
  loadMonthly();
}

function goToToday() {
  currentMonth = new Date();
  loadMonthly();
}

function viewMonth(monthStr) {
  const [year, month] = monthStr.split('-');
  currentMonth = new Date(parseInt(year), parseInt(month) - 1, 1);
  showSection('monthly');
  document.querySelectorAll('.nav-tab')[2].click();
}

function viewDaily(dateStr) {
  loadDaily(dateStr);
  showSection('daily');
  document.querySelectorAll('.nav-tab')[3].click();
}

function viewReport(dateStr) {
  window.open(`/reports/token-stats-${dateStr}.html`, '_blank');
}

// 生成报告
async function generateDaily() {
  const dateStr = document.getElementById('datePicker').value;
  const btn = event.target;
  btn.textContent = '生成中...';
  btn.disabled = true;

  const res = await fetch('/api/generate', {
    method: 'POST',
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: `date=${dateStr}`
  });

  const result = await res.json();
  btn.textContent = '生成报告';
  btn.disabled = false;

  if (result.success) {
    if (result.skipped) {
      alert('报告已存在，无需重复生成');
    } else {
      alert('报告生成成功');
    }
    loadDaily(dateStr);
  } else {
    alert('生成失败: ' + (result.error || '未知错误'));
  }
}

// 刷新昨日
async function refreshLatest() {
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const dateStr = yesterday.toISOString().split('T')[0];

  const res = await fetch('/api/generate', {
    method: 'POST',
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: `date=${dateStr}`
  });

  const result = await res.json();
  if (result.success) {
    loadOverview();
    alert(result.skipped ? '报告已存在' : '刷新成功');
  }
}

// 初始化
loadOverview();
</script>

</body>
</html>
'''
