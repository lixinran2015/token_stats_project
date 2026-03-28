"""日历生成器 - 生成月历视图"""

import json
import os
import subprocess
import tempfile
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, Set, Tuple

from .core import TokenStats


class CalendarGenerator:
    """Token 日历生成器"""

    MODEL_SHORT = {
        "claude-opus-4-6-20250527": "Opus 4.6",
        "claude-sonnet-4-6-20250514": "Sonnet 4.6",
        "claude-sonnet-4-5-20250514": "Sonnet 4.5",
        "claude-sonnet-4-20250514": "Sonnet 4",
        "claude-haiku-4-5-20251001": "Haiku 4.5",
    }

    MODEL_COLORS_MAP = {
        "Opus 4.6": "#e07850",
        "Sonnet 4.6": "#5b8fd9",
        "Sonnet 4.5": "#5b8fd9",
        "Sonnet 4": "#7fc4d4",
        "Haiku 4.5": "#6bbf7a",
    }

    FALLBACK_COLORS = ["#9b7fd4", "#d4a27f", "#d47fa8", "#7fc4d4", "#b8a060"]

    def __init__(self, stats: TokenStats):
        self.stats = stats

    def shorten_model(self, name: str) -> str:
        """缩短模型名称"""
        if name in self.MODEL_SHORT:
            return self.MODEL_SHORT[name]
        s = name.replace("claude-", "").replace("anthropic.", "")
        parts = s.rsplit("-", 1)
        if len(parts) == 2 and len(parts[1]) == 8 and parts[1].isdigit():
            s = parts[0]
        return s

    def generate(self, month: Optional[str] = None, output_path: Optional[str] = None, open_browser: bool = True) -> str:
        """
        生成 HTML 日历

        Args:
            month: 初始显示月份 YYYY-MM，默认为当月
            output_path: 输出文件路径，默认为临时文件
            open_browser: 是否自动打开浏览器

        Returns:
            生成的 HTML 文件路径
        """
        data = self._prepare_data()
        today_str = datetime.now(self.stats.LOCAL_TZ).date().isoformat()
        html = self._render_html(data, today_str, month or "")

        if output_path:
            out_path = output_path
        else:
            out_path = os.path.join(tempfile.gettempdir(), "token-calendar.html")

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)

        if open_browser:
            self._open_file(out_path)

        return out_path

    def _prepare_data(self) -> Dict[str, Any]:
        """准备日历数据"""
        # 按日聚合
        day_data = defaultdict(lambda: defaultdict(int))
        day_totals = defaultdict(int)
        day_sessions = defaultdict(set)
        day_calls = defaultdict(int)

        for r in self.stats.records:
            d = r.date.isoformat()
            model = self.shorten_model(r.model)
            tokens = r.total_tokens
            day_data[d][model] += tokens
            day_totals[d] += tokens
            day_calls[d] += 1
            day_sessions[d].add(r.session_id)

        if not day_totals:
            return {}

        # 收集所有月份
        all_dates = sorted(day_totals.keys())
        min_date = datetime.strptime(all_dates[0], "%Y-%m-%d").date()
        max_date = datetime.strptime(all_dates[-1], "%Y-%m-%d").date()

        months = set()
        d = min_date.replace(day=1)
        while d <= max_date:
            months.add(d.strftime("%Y-%m"))
            if d.month == 12:
                d = d.replace(year=d.year + 1, month=1)
            else:
                d = d.replace(month=d.month + 1)
        months = sorted(months)

        # 收集所有模型
        all_models = set()
        for models in day_data.values():
            all_models.update(models.keys())

        model_totals = defaultdict(int)
        for models in day_data.values():
            for m, t in models.items():
                model_totals[m] += t
        sorted_models = sorted(all_models, key=lambda m: -model_totals[m])

        # 分配颜色
        model_colors = {}
        fallback_idx = 0
        for m in sorted_models:
            if m in self.MODEL_COLORS_MAP:
                model_colors[m] = self.MODEL_COLORS_MAP[m]
            else:
                model_colors[m] = self.FALLBACK_COLORS[fallback_idx % len(self.FALLBACK_COLORS)]
                fallback_idx += 1

        # 构建日数据
        days = {}
        for d_str in all_dates:
            models = {m: v for m, v in day_data[d_str].items() if v > 0}
            days[d_str] = {
                "total": day_totals[d_str],
                "sessions": len(day_sessions.get(d_str, set())),
                "calls": day_calls.get(d_str, 0),
                "models": models,
            }

        max_daily = max(day_totals.values()) if day_totals else 1

        return {
            "months": months,
            "days": days,
            "models": sorted_models,
            "model_colors": model_colors,
            "model_totals": {m: model_totals[m] for m in sorted_models},
            "max_daily": max_daily,
        }

    def _render_html(self, data: dict, today_str: str, init_month: str) -> str:
        """渲染 HTML 模板"""
        html = CALENDAR_HTML
        html = html.replace("{{DATA_JSON}}", json.dumps(data, ensure_ascii=False, default=str))
        html = html.replace("{{TODAY}}", today_str)
        html = html.replace("{{INIT_MONTH}}", init_month)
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
CALENDAR_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Token Calendar</title>
<style>
  :root {
    --bg: #f4f1ec;
    --card: #ffffff;
    --text: #1c1917;
    --text-secondary: #78716c;
    --text-tertiary: #a8a29e;
    --border: rgba(0,0,0,0.06);
    --accent: #d4714f;
    --shadow: 0 1px 3px rgba(120,100,80,0.06);
    --shadow-hover: 0 8px 28px rgba(120,100,80,0.10);
    --radius: 14px;
    --radius-sm: 10px;
  }

  * { margin: 0; padding: 0; box-sizing: border-box; }

  body {
    font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Noto Sans SC', system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }

  .container { max-width: 1200px; margin: 0 auto; padding: 48px 32px 80px; }

  .header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    margin-bottom: 32px;
  }

  .header h1 { font-size: 2.2rem; font-weight: 700; letter-spacing: -0.04em; }
  .header h1 .year { font-weight: 400; color: var(--text-tertiary); margin-right: 4px; }

  .nav { display: flex; align-items: center; gap: 6px; }
  .nav button {
    width: 36px; height: 36px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border);
    background: var(--card);
    color: var(--text-secondary);
    font-size: 15px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s;
  }
  .nav button:hover { border-color: rgba(0,0,0,0.1); color: var(--text); }
  .nav button:disabled { opacity: 0.3; cursor: not-allowed; }
  .nav .today-btn { width: auto; padding: 0 18px; font-size: 0.8rem; font-weight: 600; }

  .summary-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    display: flex;
    margin-bottom: 24px;
    overflow: hidden;
  }
  .stat { flex: 1; padding: 20px 24px; border-right: 1px solid var(--border); }
  .stat:last-child { border-right: none; }
  .stat-label { font-size: 0.68rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-tertiary); margin-bottom: 4px; }
  .stat-value { font-size: 1.4rem; font-weight: 700; letter-spacing: -0.03em; }
  .stat.primary .stat-value { color: var(--accent); }

  .weekdays { display: grid; grid-template-columns: repeat(7, 1fr); gap: 8px; margin-bottom: 8px; }
  .wd { text-align: center; font-size: 0.7rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-tertiary); padding: 6px 0; }

  .cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 8px; }
  .day {
    min-height: 120px;
    border-radius: var(--radius);
    padding: 14px;
    transition: all 0.2s;
    display: flex;
    flex-direction: column;
  }
  .day.has-data { background: var(--card); border: 1px solid var(--border); box-shadow: var(--shadow); cursor: default; }
  .day.has-data:hover { box-shadow: var(--shadow-hover); transform: translateY(-2px); }
  .day.no-data { background: rgba(0,0,0,0.01); border: 1.5px dashed rgba(0,0,0,0.13); }
  .day.empty { background: transparent; min-height: 40px; }
  .day.today { border-color: var(--accent) !important; box-shadow: 0 0 0 1px var(--accent), var(--shadow) !important; }

  .day-num { font-size: 1.1rem; font-weight: 700; margin-bottom: 6px; display: flex; align-items: center; gap: 5px; }
  .day.no-data .day-num { color: var(--text-tertiary); font-weight: 500; }
  .today-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--accent); }

  .day-total { font-size: 1.2rem; font-weight: 700; letter-spacing: -0.03em; line-height: 1.2; margin-bottom: 4px; }
  .day-meta { font-size: 0.68rem; color: var(--text-tertiary); margin-bottom: 6px; }

  .model-pills { display: flex; flex-direction: column; gap: 2px; margin-top: auto; }
  .model-pill { display: flex; align-items: center; gap: 4px; font-size: 0.65rem; color: var(--text-secondary); line-height: 1.3; }
  .model-pill .mp-dot { width: 5px; height: 5px; border-radius: 2px; flex-shrink: 0; }
  .model-pill .mp-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .model-pill .mp-val { font-weight: 600; color: var(--text); }

  .model-bar { display: flex; height: 4px; border-radius: 2px; overflow: hidden; margin-top: 12px; background: rgba(0,0,0,0.04); }
  .model-bar .seg { height: 100%; min-width: 2px; }

  .footer { text-align: center; margin-top: 48px; font-size: 0.75rem; color: var(--text-tertiary); }

  @media (max-width: 900px) {
    .container { padding: 24px 16px 60px; }
    .header h1 { font-size: 1.6rem; }
    .summary-card { flex-wrap: wrap; }
    .stat { min-width: 45%; border-bottom: 1px solid var(--border); }
    .cal-grid, .weekdays { gap: 4px; }
    .day { min-height: 90px; padding: 8px; }
    .day-total { font-size: 0.9rem; }
    .model-pills { display: none; }
  }
</style>
</head>
<body>

<div class="container">
  <div class="header">
    <h1 id="calTitle"></h1>
    <div class="nav">
      <button id="prevBtn" title="上月">&#8249;</button>
      <button class="today-btn" id="todayBtn">今天</button>
      <button id="nextBtn" title="下月">&#8250;</button>
    </div>
  </div>

  <div class="summary-card" id="summaryCard"></div>

  <div class="weekdays">
    <div class="wd">周一</div>
    <div class="wd">周二</div>
    <div class="wd">周三</div>
    <div class="wd">周四</div>
    <div class="wd">周五</div>
    <div class="wd">周六</div>
    <div class="wd">周日</div>
  </div>

  <div class="cal-grid" id="calGrid"></div>
</div>

<div class="footer">token-stats · Claude Code</div>

<script>
const DATA = {{DATA_JSON}};
const TODAY = '{{TODAY}}';
const MONTH_NAMES = ['一月','二月','三月','四月','五月','六月','七月','八月','九月','十月','十一月','十二月'];

let currentYear, currentMonth;

function fmtTick(v) {
  if (v >= 1e8) return (v/1e8).toFixed(1) + '亿';
  if (v >= 1e4) return (v/1e4).toFixed(0) + '万';
  if (v >= 1e3) return (v/1e3).toFixed(1) + '千';
  return v.toString();
}

function pad2(n) { return String(n).padStart(2, '0'); }
function dateStr(y, m, d) { return `${y}-${pad2(m)}-${pad2(d)}`; }
function daysInMonth(y, m) { return new Date(y, m, 0).getDate(); }
function firstDayOfWeekMon(y, m) { return (new Date(y, m - 1, 1).getDay() + 6) % 7; }

function renderMonth(y, m) {
  currentYear = y;
  currentMonth = m;
  const monthStr = `${y}-${pad2(m)}`;

  document.getElementById('calTitle').innerHTML = `<span class="year">${y}</span>${MONTH_NAMES[m-1]}`;

  const idx = DATA.months.indexOf(monthStr);
  document.getElementById('prevBtn').disabled = idx <= 0;
  document.getElementById('nextBtn').disabled = idx >= DATA.months.length - 1;

  let monthTotal = 0, monthCalls = 0, monthSessions = 0, monthActiveDays = 0;
  const nDays = daysInMonth(y, m);
  for (let d = 1; d <= nDays; d++) {
    const ds = dateStr(y, m, d);
    const info = DATA.days[ds];
    if (info) {
      monthTotal += info.total;
      monthCalls += info.calls;
      monthSessions += info.sessions;
      monthActiveDays++;
    }
  }

  document.getElementById('summaryCard').innerHTML = `
    <div class="stat primary"><div class="stat-label">月度总量</div><div class="stat-value">${fmtTick(monthTotal)}</div></div>
    <div class="stat"><div class="stat-label">日均消耗</div><div class="stat-value">${monthActiveDays > 0 ? fmtTick(Math.floor(monthTotal / monthActiveDays)) : '—'}</div></div>
    <div class="stat"><div class="stat-label">活跃天数</div><div class="stat-value">${monthActiveDays} <span style="font-size:0.8rem;font-weight:400;color:var(--text-tertiary)">/ ${nDays}</span></div></div>
    <div class="stat"><div class="stat-label">会话</div><div class="stat-value">${monthSessions.toLocaleString()}</div></div>
    <div class="stat"><div class="stat-label">调用</div><div class="stat-value">${monthCalls.toLocaleString()}</div></div>
  `;

  const grid = document.getElementById('calGrid');
  grid.innerHTML = '';
  const startDay = firstDayOfWeekMon(y, m);

  for (let i = 0; i < startDay; i++) {
    const cell = document.createElement('div');
    cell.className = 'day empty';
    grid.appendChild(cell);
  }

  for (let d = 1; d <= nDays; d++) {
    const ds = dateStr(y, m, d);
    const info = DATA.days[ds];
    const isToday = ds === TODAY;
    const hasData = info && info.total > 0;

    const cell = document.createElement('div');
    cell.className = 'day' + (hasData ? ' has-data' : ' no-data') + (isToday ? ' today' : '');

    const numEl = document.createElement('div');
    numEl.className = 'day-num';
    numEl.innerHTML = d + (isToday ? ' <span class="today-dot"></span>' : '');
    cell.appendChild(numEl);

    if (hasData) {
      const totalEl = document.createElement('div');
      totalEl.className = 'day-total';
      totalEl.textContent = fmtTick(info.total);
      cell.appendChild(totalEl);

      const metaEl = document.createElement('div');
      metaEl.className = 'day-meta';
      metaEl.textContent = `${info.sessions} 会话 · ${info.calls} 调用`;
      cell.appendChild(metaEl);

      const dayModels = Object.entries(info.models).sort((a, b) => b[1] - a[1]);
      const pillsEl = document.createElement('div');
      pillsEl.className = 'model-pills';
      dayModels.slice(0, 3).forEach(([model, val]) => {
        const pill = document.createElement('div');
        pill.className = 'model-pill';
        pill.innerHTML = `<span class="mp-dot" style="background:${DATA.model_colors[model] || '#999'}"></span><span class="mp-name">${model}</span><span class="mp-val">${fmtTick(val)}</span>`;
        pillsEl.appendChild(pill);
      });
      cell.appendChild(pillsEl);

      const bar = document.createElement('div');
      bar.className = 'model-bar';
      dayModels.forEach(([model, val]) => {
        const seg = document.createElement('div');
        seg.className = 'seg';
        seg.style.width = (val / info.total * 100).toFixed(1) + '%';
        seg.style.background = DATA.model_colors[model] || '#999';
        bar.appendChild(seg);
      });
      cell.appendChild(bar);
    }

    grid.appendChild(cell);
  }

  const totalCells = startDay + nDays;
  const trailing = totalCells % 7 === 0 ? 0 : 7 - (totalCells % 7);
  for (let i = 0; i < trailing; i++) {
    const cell = document.createElement('div');
    cell.className = 'day empty';
    grid.appendChild(cell);
  }
}

function prevMonth() {
  let y = currentYear, m = currentMonth - 1;
  if (m < 1) { m = 12; y--; }
  renderMonth(y, m);
}

function nextMonth() {
  let y = currentYear, m = currentMonth + 1;
  if (m > 12) { m = 1; y++; }
  renderMonth(y, m);
}

function goToday() {
  const [y, m] = TODAY.split('-').map(Number);
  renderMonth(y, m);
}

document.getElementById('prevBtn').onclick = prevMonth;
document.getElementById('nextBtn').onclick = nextMonth;
document.getElementById('todayBtn').onclick = goToday;

document.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowLeft') prevMonth();
  else if (e.key === 'ArrowRight') nextMonth();
});

const initMonth = '{{INIT_MONTH}}' || TODAY.slice(0, 7);
const [initY, initM] = initMonth.split('-').map(Number);
renderMonth(initY, initM);
</script>
</body>
</html>"""
