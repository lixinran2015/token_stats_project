"""仪表盘生成器 - 生成 HTML 可视化报告"""

import json
import os
import subprocess
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Optional, Dict, Any

from .core import TokenStats


class DashboardGenerator:
    """Token 统计仪表盘生成器"""

    def __init__(self, stats: TokenStats):
        self.stats = stats

    def generate(self, output_path: Optional[str] = None, open_browser: bool = True) -> str:
        """
        生成 HTML 仪表盘

        Args:
            output_path: 输出文件路径，默认为临时文件
            open_browser: 是否自动打开浏览器

        Returns:
            生成的 HTML 文件路径
        """
        data = self._prepare_data()
        html = self._render_html(data)

        if output_path:
            out_path = output_path
        else:
            out_path = os.path.join(tempfile.gettempdir(), "token-stats.html")

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)

        if open_browser:
            self._open_file(out_path)

        return out_path

    def _prepare_data(self) -> Dict[str, Any]:
        """准备前端所需数据"""
        summary = self.stats.get_summary()
        if not summary:
            return {}

        daily_stats = self.stats.get_daily_stats()
        model_stats = self.stats.get_model_stats()
        hourly_stats = self.stats.get_hourly_stats()

        # 构建日度数据
        date_range = summary["date_range"]
        all_dates = []
        d = date_range[0]
        while d <= date_range[1]:
            all_dates.append(str(d))
            d += timedelta(days=1)

        daily = []
        for ds in all_dates:
            d = date.fromisoformat(ds)
            if d in daily_stats:
                s = daily_stats[d]
                daily.append({
                    "date": ds,
                    "input": s["input"],
                    "cache_write": s["cache_write"],
                    "cache_read": s["cache_read"],
                    "output": s["output"],
                    "total": s["total"],
                    "sessions": s["sessions"],
                    "messages": s["messages"]
                })
            else:
                daily.append({
                    "date": ds, "input": 0, "cache_write": 0,
                    "cache_read": 0, "output": 0, "total": 0,
                    "sessions": 0, "messages": 0
                })

        # 构建周度数据
        weekly = self._aggregate_by_week(daily)
        monthly = self._aggregate_by_month(daily)

        # 模型列表
        grand_total = summary["grand_total"]
        models = []
        for name, m in model_stats.items():
            t = m["input"] + m["cache_write"] + m["cache_read"] + m["output"]
            if t == 0:
                continue
            models.append({
                "name": name,
                "total": t,
                "pct": round(t / grand_total * 100, 1) if grand_total else 0,
                "messages": m["messages"]
            })

        return {
            "totals": summary["totals"],
            "grand_total": grand_total,
            "sessions": summary["sessions"],
            "messages": summary["messages"],
            "days": summary["days"],
            "daily_avg": summary["daily_avg"],
            "min_date": str(date_range[0]),
            "max_date": str(date_range[1]),
            "daily": daily,
            "weekly": weekly,
            "monthly": monthly,
            "models": models,
            "hourly": hourly_stats,
        }

    def _aggregate_by_week(self, daily: list) -> list:
        """按周聚合数据"""
        from collections import defaultdict

        weeks = defaultdict(lambda: {
            "input": 0, "cache_write": 0, "cache_read": 0, "output": 0,
            "total": 0, "sessions": set(), "messages": 0
        })

        for d in daily:
            if d["total"] == 0:
                continue
            dt = date.fromisoformat(d["date"])
            iso = dt.isocalendar()
            wk = f"{iso[0]}-W{iso[1]:02d}"
            weeks[wk]["input"] += d["input"]
            weeks[wk]["cache_write"] += d["cache_write"]
            weeks[wk]["cache_read"] += d["cache_read"]
            weeks[wk]["output"] += d["output"]
            weeks[wk]["total"] += d["total"]
            weeks[wk]["messages"] += d["messages"]

        return [
            {
                "week": wk,
                "input": v["input"],
                "cache_write": v["cache_write"],
                "cache_read": v["cache_read"],
                "output": v["output"],
                "total": v["total"],
                "sessions": len(v["sessions"]),
                "messages": v["messages"]
            }
            for wk, v in sorted(weeks.items())
        ]

    def _aggregate_by_month(self, daily: list) -> list:
        """按月聚合数据"""
        from collections import defaultdict

        months = defaultdict(lambda: {
            "input": 0, "cache_write": 0, "cache_read": 0, "output": 0,
            "total": 0, "sessions": set(), "messages": 0
        })

        for d in daily:
            mo = d["date"][:7]  # YYYY-MM
            months[mo]["input"] += d["input"]
            months[mo]["cache_write"] += d["cache_write"]
            months[mo]["cache_read"] += d["cache_read"]
            months[mo]["output"] += d["output"]
            months[mo]["total"] += d["total"]
            months[mo]["messages"] += d["messages"]

        return [
            {
                "month": mo,
                "input": v["input"],
                "cache_write": v["cache_write"],
                "cache_read": v["cache_read"],
                "output": v["output"],
                "total": v["total"],
                "sessions": len(v["sessions"]),
                "messages": v["messages"]
            }
            for mo, v in sorted(months.items())
        ]

    def _render_html(self, data: dict) -> str:
        """渲染 HTML 模板"""
        html = HTML_TEMPLATE
        html = html.replace("{{DATA_JSON}}", json.dumps(data, ensure_ascii=False, default=str))
        return html

    @staticmethod
    def _open_file(path: str):
        """跨平台打开文件"""
        import platform
        system = platform.system()
        if system == "Darwin":
            subprocess.run(["open", path], check=False)
        elif system == "Linux":
            subprocess.run(["xdg-open", path], check=False)
        elif system == "Windows":
            os.startfile(path)


# HTML 模板
HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Token 用量仪表盘</title>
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
    max-width: 1120px;
    margin: 0 auto;
    padding: 48px 24px 80px;
  }

  .header { margin-bottom: 24px; }
  .header h1 {
    font-size: 32px;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: var(--text);
  }
  .header .subtitle {
    font-size: 15px;
    color: var(--text-tertiary);
    margin-top: 6px;
  }
  .header .subtitle span { color: var(--accent); font-weight: 600; }

  .stats-row {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin-bottom: 32px;
  }
  .stat-card {
    background: var(--card);
    border-radius: var(--radius);
    padding: 24px;
    box-shadow: var(--shadow);
    transition: box-shadow 0.2s ease, transform 0.2s ease;
  }
  .stat-card:hover {
    box-shadow: var(--shadow-hover);
    transform: translateY(-1px);
  }
  .stat-card .label {
    font-size: 13px;
    color: var(--text-tertiary);
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 8px;
  }
  .stat-card .value {
    font-size: 28px;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: var(--text);
  }
  .stat-card .detail {
    font-size: 13px;
    color: var(--text-secondary);
    margin-top: 4px;
  }
  .stat-card.accent {
    background: var(--accent);
    color: white;
  }
  .stat-card.accent .label { color: rgba(255,255,255,0.75); }
  .stat-card.accent .value { color: white; }
  .stat-card.accent .detail { color: rgba(255,255,255,0.8); }

  .chart-card {
    background: var(--card);
    border-radius: var(--radius);
    padding: 28px;
    box-shadow: var(--shadow);
    margin-bottom: 24px;
  }
  .chart-card h2 {
    font-size: 17px;
    font-weight: 650;
    color: var(--text);
    margin-bottom: 20px;
  }
  .chart-card .chart-wrap { position: relative; width: 100%; }

  .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
  .row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 24px; }

  .breakdown-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-top: 16px;
  }
  .breakdown-item {
    background: var(--bg);
    border-radius: var(--radius-sm);
    padding: 16px;
  }
  .breakdown-item .b-label {
    font-size: 12px;
    color: var(--text-tertiary);
    font-weight: 500;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .breakdown-item .b-label .dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    display: inline-block;
  }
  .breakdown-item .b-value {
    font-size: 20px;
    font-weight: 700;
    margin-top: 4px;
    letter-spacing: -0.3px;
  }
  .breakdown-item .b-pct { font-size: 12px; color: var(--text-tertiary); }

  .model-list { list-style: none; }
  .model-item {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px 0;
    border-bottom: 1px solid var(--border);
  }
  .model-item:last-child { border-bottom: none; }
  .model-bar-bg {
    flex: 1;
    height: 6px;
    background: var(--bg);
    border-radius: 3px;
    overflow: hidden;
  }
  .model-bar {
    height: 100%;
    border-radius: 3px;
    transition: width 0.6s ease;
  }
  .model-name {
    font-size: 13px;
    font-weight: 500;
    min-width: 180px;
    color: var(--text);
  }
  .model-pct {
    font-size: 13px;
    color: var(--text-tertiary);
    min-width: 50px;
    text-align: right;
  }
  .model-total {
    font-size: 13px;
    color: var(--text-secondary);
    font-weight: 600;
    min-width: 60px;
    text-align: right;
  }

  .heatmap-row {
    display: flex;
    gap: 4px;
    align-items: end;
    height: 100px;
    padding-top: 8px;
  }
  .heatmap-bar {
    flex: 1;
    background: var(--accent-light);
    border-radius: 4px 4px 0 0;
    min-height: 2px;
    transition: background 0.2s;
    position: relative;
  }
  .heatmap-bar:hover { background: var(--accent); }
  .heatmap-labels {
    display: flex;
    gap: 4px;
    margin-top: 6px;
  }
  .heatmap-labels span {
    flex: 1;
    text-align: center;
    font-size: 10px;
    color: var(--text-tertiary);
  }

  .footer {
    text-align: center;
    margin-top: 48px;
    font-size: 13px;
    color: var(--text-tertiary);
  }

  @media (max-width: 768px) {
    .stats-row { grid-template-columns: repeat(2, 1fr); }
    .row-2, .row-3 { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<div class="container">
  <div class="header">
    <h1>Token 用量仪表盘</h1>
    <div class="subtitle" id="subtitle"></div>
  </div>

  <div class="stats-row">
    <div class="stat-card accent">
      <div class="label">总消耗</div>
      <div class="value" id="totalValue"></div>
      <div class="detail" id="totalDetail"></div>
    </div>
    <div class="stat-card">
      <div class="label">日均消耗</div>
      <div class="value" id="avgValue"></div>
      <div class="detail">每天</div>
    </div>
    <div class="stat-card">
      <div class="label">会话数</div>
      <div class="value" id="sessionsValue"></div>
      <div class="detail" id="sessionsDetail"></div>
    </div>
    <div class="stat-card">
      <div class="label">消息数</div>
      <div class="value" id="messagesValue"></div>
      <div class="detail">助手回复</div>
    </div>
  </div>

  <div class="chart-card">
    <h2>日度趋势</h2>
    <div class="chart-wrap"><canvas id="dailyChart" height="80"></canvas></div>
  </div>

  <div class="row-2">
    <div class="chart-card">
      <h2>周度统计</h2>
      <div class="chart-wrap"><canvas id="weeklyChart" height="120"></canvas></div>
    </div>
    <div class="chart-card">
      <h2>月度统计</h2>
      <div class="chart-wrap"><canvas id="monthlyChart" height="120"></canvas></div>
    </div>
  </div>

  <div class="row-3">
    <div class="chart-card">
      <h2>Token 构成</h2>
      <div class="chart-wrap" style="max-width:220px;margin:0 auto;">
        <canvas id="breakdownChart"></canvas>
      </div>
      <div class="breakdown-grid">
        <div class="breakdown-item">
          <div class="b-label"><span class="dot" style="background:#e07850"></span>输入</div>
          <div class="b-value" id="inputFmt"></div>
          <div class="b-pct" id="inputPct"></div>
        </div>
        <div class="breakdown-item">
          <div class="b-label"><span class="dot" style="background:#5b8fd9"></span>缓存写入</div>
          <div class="b-value" id="cacheWriteFmt"></div>
          <div class="b-pct" id="cacheWritePct"></div>
        </div>
        <div class="breakdown-item">
          <div class="b-label"><span class="dot" style="background:#9b7fd4"></span>缓存读取</div>
          <div class="b-value" id="cacheReadFmt"></div>
          <div class="b-pct" id="cacheReadPct"></div>
        </div>
        <div class="breakdown-item">
          <div class="b-label"><span class="dot" style="background:#6bbf7a"></span>输出</div>
          <div class="b-value" id="outputFmt"></div>
          <div class="b-pct" id="outputPct"></div>
        </div>
      </div>
    </div>

    <div class="chart-card">
      <h2>模型分布</h2>
      <ul class="model-list" id="modelList"></ul>
    </div>

    <div class="chart-card">
      <h2>24 小时活跃度</h2>
      <div class="heatmap-row" id="heatmap"></div>
      <div class="heatmap-labels" id="heatmapLabels"></div>
    </div>
  </div>
</div>

<div class="footer">由 token-stats 生成 · Claude Code</div>

<script>
const DATA = {{DATA_JSON}};

const C = {
  accent: '#e07850',
  accentLight: 'rgba(224,120,80,0.15)',
  blue: '#5b8fd9',
  blueLight: 'rgba(91,143,217,0.15)',
  purple: '#9b7fd4',
  purpleLight: 'rgba(155,127,212,0.15)',
  green: '#6bbf7a',
  greenLight: 'rgba(107,191,122,0.15)',
  grid: 'rgba(0,0,0,0.04)',
  text: '#6b6560',
};

const MODEL_COLORS = ['#e07850', '#5b8fd9', '#9b7fd4', '#6bbf7a', '#d4a27f', '#7fc4d4', '#d47fa8'];

Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Inter', sans-serif";
Chart.defaults.font.size = 12;
Chart.defaults.color = C.text;

function fmtTick(v) {
  if (v >= 1e8) return (v/1e8).toFixed(1) + '亿';
  if (v >= 1e4) return (v/1e4).toFixed(0) + '万';
  if (v >= 1e3) return (v/1e3).toFixed(0) + '千';
  return v;
}

function pct(part, total) {
  return total > 0 ? (part / total * 100).toFixed(1) : '0';
}

// Update summary
const totals = DATA.totals;
const grandTotal = DATA.grand_total;
const dailyAvg = DATA.daily_avg;

document.getElementById('subtitle').innerHTML = `${DATA.min_date} → ${DATA.max_date}（${DATA.days} 天）· 累计 <span>${fmtTick(grandTotal)}</span>`;
document.getElementById('totalValue').textContent = fmtTick(grandTotal);
document.getElementById('totalDetail').textContent = grandTotal.toLocaleString();
document.getElementById('avgValue').textContent = fmtTick(dailyAvg);
document.getElementById('sessionsValue').textContent = DATA.sessions.toLocaleString();
document.getElementById('sessionsDetail').textContent = '日均 ' + (DATA.sessions / DATA.days).toFixed(1) + ' 个';
document.getElementById('messagesValue').textContent = DATA.messages.toLocaleString();

// Daily chart
new Chart(document.getElementById('dailyChart'), {
  type: 'line',
  data: {
    labels: DATA.daily.map(d => d.date.slice(5)),
    datasets: [
      { label: '输入', data: DATA.daily.map(d => d.input), backgroundColor: C.accentLight, borderColor: C.accent, borderWidth: 1.5, fill: true, tension: 0.35, pointRadius: 0, pointHoverRadius: 4 },
      { label: '缓存读取', data: DATA.daily.map(d => d.cache_read), backgroundColor: C.purpleLight, borderColor: C.purple, borderWidth: 1.5, fill: true, tension: 0.35, pointRadius: 0, pointHoverRadius: 4 },
      { label: '缓存写入', data: DATA.daily.map(d => d.cache_write), backgroundColor: C.blueLight, borderColor: C.blue, borderWidth: 1.5, fill: true, tension: 0.35, pointRadius: 0, pointHoverRadius: 4 },
      { label: '输出', data: DATA.daily.map(d => d.output), backgroundColor: C.greenLight, borderColor: C.green, borderWidth: 1.5, fill: true, tension: 0.35, pointRadius: 0, pointHoverRadius: 4 },
    ]
  },
  options: {
    responsive: true,
    plugins: { legend: { display: true, position: 'top', labels: { boxWidth: 10, padding: 16, usePointStyle: true } }, tooltip: { mode: 'index', intersect: false, callbacks: { label: ctx => ctx.dataset.label + ': ' + fmtTick(ctx.raw) } } },
    scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 16 } }, y: { grid: { color: C.grid }, ticks: { callback: fmtTick }, stacked: false } },
    interaction: { mode: 'index', intersect: false },
  }
});

// Weekly chart
new Chart(document.getElementById('weeklyChart'), {
  type: 'bar',
  data: {
    labels: DATA.weekly.map(w => w.week),
    datasets: [
      { label: '输入', data: DATA.weekly.map(w => w.input), backgroundColor: C.accent, borderRadius: 4 },
      { label: '缓存读取', data: DATA.weekly.map(w => w.cache_read), backgroundColor: C.purple, borderRadius: 4 },
      { label: '缓存写入', data: DATA.weekly.map(w => w.cache_write), backgroundColor: C.blue, borderRadius: 4 },
      { label: '输出', data: DATA.weekly.map(w => w.output), backgroundColor: C.green, borderRadius: 4 },
    ]
  },
  options: {
    responsive: true,
    plugins: { legend: { display: true, position: 'top', labels: { boxWidth: 8, padding: 12, usePointStyle: true } }, tooltip: { callbacks: { label: ctx => ctx.dataset.label + ': ' + fmtTick(ctx.raw) } } },
    scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: { color: C.grid }, ticks: { callback: fmtTick } } }
  }
});

// Monthly chart
new Chart(document.getElementById('monthlyChart'), {
  type: 'bar',
  data: {
    labels: DATA.monthly.map(m => m.month),
    datasets: [
      { label: '输入', data: DATA.monthly.map(m => m.input), backgroundColor: C.accent, borderRadius: 6 },
      { label: '缓存读取', data: DATA.monthly.map(m => m.cache_read), backgroundColor: C.purple, borderRadius: 6 },
      { label: '缓存写入', data: DATA.monthly.map(m => m.cache_write), backgroundColor: C.blue, borderRadius: 6 },
      { label: '输出', data: DATA.monthly.map(m => m.output), backgroundColor: C.green, borderRadius: 6 },
    ]
  },
  options: {
    responsive: true,
    plugins: { legend: { display: true, position: 'top', labels: { boxWidth: 8, padding: 12, usePointStyle: true } }, tooltip: { callbacks: { label: ctx => ctx.dataset.label + ': ' + fmtTick(ctx.raw) } } },
    scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: { color: C.grid }, ticks: { callback: fmtTick } } }
  }
});

// Breakdown doughnut
new Chart(document.getElementById('breakdownChart'), {
  type: 'doughnut',
  data: {
    labels: ['输入', '缓存写入', '缓存读取', '输出'],
    datasets: [{ data: [totals.input, totals.cache_write, totals.cache_read, totals.output], backgroundColor: [C.accent, C.blue, C.purple, C.green], borderWidth: 0, spacing: 2 }]
  },
  options: { cutout: '68%', plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => ctx.label + ': ' + fmtTick(ctx.raw) } } } }
});

document.getElementById('inputFmt').textContent = fmtTick(totals.input);
document.getElementById('inputPct').textContent = pct(totals.input, grandTotal) + '%';
document.getElementById('cacheWriteFmt').textContent = fmtTick(totals.cache_write);
document.getElementById('cacheWritePct').textContent = pct(totals.cache_write, grandTotal) + '%';
document.getElementById('cacheReadFmt').textContent = fmtTick(totals.cache_read);
document.getElementById('cacheReadPct').textContent = pct(totals.cache_read, grandTotal) + '%';
document.getElementById('outputFmt').textContent = fmtTick(totals.output);
document.getElementById('outputPct').textContent = pct(totals.output, grandTotal) + '%';

// Model list
const modelList = document.getElementById('modelList');
DATA.models.forEach((m, i) => {
  const color = MODEL_COLORS[i % MODEL_COLORS.length];
  const li = document.createElement('li');
  li.className = 'model-item';
  li.innerHTML = `<span class="model-name">${m.name.replace('claude-', '').replace(/-\d{8}$/, '')}</span><div class="model-bar-bg"><div class="model-bar" style="width:${m.pct}%;background:${color}"></div></div><span class="model-total">${fmtTick(m.total)}</span><span class="model-pct">${m.pct}%</span>`;
  modelList.appendChild(li);
});

// Hourly heatmap
const heatmap = document.getElementById('heatmap');
const heatLabels = document.getElementById('heatmapLabels');
const maxH = Math.max(...DATA.hourly);
DATA.hourly.forEach((v, h) => {
  const p = maxH > 0 ? (v / maxH * 100) : 0;
  const bar = document.createElement('div');
  bar.className = 'heatmap-bar';
  bar.style.height = Math.max(p, 2) + '%';
  bar.title = h + ':00 — ' + fmtTick(v);
  if (p > 70) bar.style.background = '#e07850';
  else if (p > 40) bar.style.background = '#f0a880';
  heatmap.appendChild(bar);

  const lbl = document.createElement('span');
  lbl.textContent = h % 3 === 0 ? h + '' : '';
  heatLabels.appendChild(lbl);
});
</script>
</body>
</html>"""
