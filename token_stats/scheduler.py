"""定时任务调度器 - 每日自动统计 Token 用量"""

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .core import TokenStats
from .dashboard import DashboardGenerator


class DailyReporter:
    """每日 Token 用量报告生成器"""

    def __init__(self, output_dir: Optional[Path] = None, projects_dir: Optional[Path] = None):
        """
        初始化日报生成器

        Args:
            output_dir: 报告输出目录，默认为当前目录下的 reports/
            projects_dir: Claude Code 项目目录，默认为 ~/.claude/projects
        """
        if output_dir is None:
            output_dir = Path.cwd() / "reports"
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.stats = TokenStats(projects_dir)

    def generate_yesterday_report(self) -> str:
        """生成昨日报告，返回生成的文件路径"""
        yesterday = date.today() - timedelta(days=1)
        return self.generate_report_for_date(yesterday)

    def generate_report_for_date(self, target_date: date) -> str:
        """生成指定日期的报告"""
        # 扫描指定日期的数据
        self.stats.scan(since=target_date, until=target_date)

        if not self.stats.records:
            print(f"{target_date} 无数据", file=sys.stderr)
            return ""

        # 生成报告文件名
        date_str = target_date.strftime("%Y-%m-%d")
        report_path = self.output_dir / f"token-stats-{date_str}.html"

        # 生成仪表盘
        generator = DashboardGenerator(self.stats)
        generator.generate(output_path=str(report_path), open_browser=False)

        # 同时生成 JSON 摘要
        summary = self._generate_summary(target_date)
        json_path = self.output_dir / f"token-stats-{date_str}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        print(f"报告已生成: {report_path}", file=sys.stderr)
        print(f"摘要已生成: {json_path}", file=sys.stderr)

        return str(report_path)

    def _generate_summary(self, target_date: date) -> dict:
        """生成 JSON 摘要"""
        summary = self.stats.get_summary()
        daily = self.stats.get_daily_stats()
        models = self.stats.get_model_stats()

        date_stats = daily.get(target_date, {})

        return {
            "date": target_date.isoformat(),
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_tokens": summary.get("grand_total", 0),
                "sessions": summary.get("sessions", 0),
                "messages": summary.get("messages", 0),
            },
            "breakdown": {
                "input": date_stats.get("input", 0),
                "cache_write": date_stats.get("cache_write", 0),
                "cache_read": date_stats.get("cache_read", 0),
                "output": date_stats.get("output", 0),
            },
            "models": {
                name: {
                    "total": m["input"] + m["cache_write"] + m["cache_read"] + m["output"],
                    "messages": m["messages"]
                }
                for name, m in models.items()
            }
        }

    def get_report_history(self, days: int = 7) -> list:
        """获取最近 N 天的报告历史（从当前目录的 reports/ 中查找）"""
        reports = []
        # 在当前目录及其子目录 reports/ 中查找
        search_dirs = [self.output_dir]
        if self.output_dir != Path.cwd() / "reports":
            search_dirs.append(Path.cwd() / "reports")

        for i in range(days):
            d = date.today() - timedelta(days=i+1)
            date_str = d.strftime("%Y-%m-%d")

            # 在所有搜索目录中查找
            for search_dir in search_dirs:
                json_path = search_dir / f"token-stats-{date_str}.json"
                if json_path.exists():
                    with open(json_path, "r", encoding="utf-8") as f:
                        reports.append(json.load(f))
                    break  # 找到就跳出

        return reports


def run_daily_job():
    """执行每日任务（供调度器调用）- 智能去重，已统计过的不重复统计"""
    yesterday = date.today() - timedelta(days=1)
    date_str = yesterday.strftime("%Y-%m-%d")

    print(f"[{datetime.now()}] 开始执行每日 Token 统计任务...", file=sys.stderr)
    print(f"[{datetime.now()}] 目标日期: {date_str}", file=sys.stderr)

    # 检查是否已存在报告（智能去重）
    reports_dir = Path.cwd() / "reports"
    json_path = reports_dir / f"token-stats-{date_str}.json"
    html_path = reports_dir / f"token-stats-{date_str}.html"

    if json_path.exists() and html_path.exists():
        print(f"[{datetime.now()}] 报告已存在，跳过统计: {html_path}", file=sys.stderr)
        return str(html_path)

    # 生成新报告
    reporter = DailyReporter()
    report_path = reporter.generate_report_for_date(yesterday)

    if report_path:
        print(f"[{datetime.now()}] 任务完成: {report_path}", file=sys.stderr)
    else:
        print(f"[{datetime.now()}] 任务完成: 无数据", file=sys.stderr)

    return report_path


def setup_cron_job():
    """设置 cron 定时任务（每日 00:30）"""
    import platform

    if platform.system() != "Darwin" and platform.system() != "Linux":
        print("不支持的操作系统，请手动设置定时任务", file=sys.stderr)
        return False

    # 获取当前脚本路径
    script_path = Path(__file__).parent / "cron_runner.py"

    # 获取项目根目录（当前工作目录）
    project_dir = Path.cwd()
    log_path = project_dir / "cron.log"

    # 创建 cron 任务 - 切换到项目目录执行
    cron_line = f"30 0 * * * cd {project_dir} && {sys.executable} {script_path} >> {log_path} 2>&1"

    # 读取现有 crontab
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    existing_crontab = result.stdout if result.returncode == 0 else ""

    # 检查是否已存在
    if "token_stats" in existing_crontab:
        print("定时任务已存在", file=sys.stderr)
        return True

    # 添加新任务
    new_crontab = existing_crontab.strip() + "\n" + cron_line + "\n"

    # 写入 crontab
    proc = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE, text=True)
    proc.communicate(input=new_crontab)

    if proc.returncode == 0:
        print(f"定时任务已设置: 每日 00:30 执行", file=sys.stderr)
        print(f"日志位置: {log_path}", file=sys.stderr)
        print(f"报告输出: {project_dir}/reports/", file=sys.stderr)
        return True
    else:
        print("设置定时任务失败", file=sys.stderr)
        return False


def remove_cron_job():
    """移除 cron 定时任务"""
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if result.returncode != 0:
        print("没有现有的定时任务", file=sys.stderr)
        return

    lines = result.stdout.strip().split("\n")
    new_lines = [line for line in lines if "token_stats" not in line]

    if len(lines) == len(new_lines):
        print("未找到 token_stats 定时任务", file=sys.stderr)
        return

    new_crontab = "\n".join(new_lines) + "\n"
    proc = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE, text=True)
    proc.communicate(input=new_crontab)

    if proc.returncode == 0:
        print("定时任务已移除", file=sys.stderr)
    else:
        print("移除定时任务失败", file=sys.stderr)
