"""命令行接口"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

import click

from .core import TokenStats
from .dashboard import DashboardGenerator
from .calendar import CalendarGenerator
from .scheduler import DailyReporter, run_daily_job, setup_cron_job, remove_cron_job
from .server import StatsServer


@click.command(name="token-stats")
@click.option("--since", type=str, help="起始日期 YYYY-MM-DD")
@click.option("--until", type=str, help="截止日期 YYYY-MM-DD")
@click.option("--no-open", is_flag=True, help="不自动打开浏览器")
@click.option("-o", "--output", type=str, help="输出文件路径")
@click.option("--projects-dir", type=str, help="Claude Code 项目目录")
def dashboard(since, until, no_open, output, projects_dir):
    """生成 Token 用量仪表盘"""
    since_dt = datetime.strptime(since, "%Y-%m-%d").date() if since else None
    until_dt = datetime.strptime(until, "%Y-%m-%d").date() if until else None

    projects_path = Path(projects_dir) if projects_dir else None

    click.echo("正在扫描会话文件...", err=True)
    stats = TokenStats(projects_path)
    files = stats.find_jsonl_files()
    click.echo(f"找到 {len(files)} 个文件，解析中...", err=True)

    stats.scan(since_dt, until_dt)
    click.echo(f"完成：{len(stats.records)} 条消息", err=True)

    if not stats.records:
        click.echo("指定范围内无数据", err=True)
        sys.exit(1)

    generator = DashboardGenerator(stats)
    out_path = generator.generate(output_path=output, open_browser=not no_open)
    click.echo(f"报告已生成：{out_path}", err=True)


@click.command(name="token-calendar")
@click.option("--month", type=str, help="初始显示月份 YYYY-MM")
@click.option("--no-open", is_flag=True, help="不自动打开浏览器")
@click.option("-o", "--output", type=str, help="输出文件路径")
@click.option("--projects-dir", type=str, help="Claude Code 项目目录")
def calendar(month, no_open, output, projects_dir):
    """生成 Token 日历"""
    projects_path = Path(projects_dir) if projects_dir else None

    click.echo("正在扫描会话文件...", err=True)
    stats = TokenStats(projects_path)
    files = stats.find_jsonl_files()
    click.echo(f"找到 {len(files)} 个文件，解析中...", err=True)

    stats.scan()
    click.echo(f"完成：{len(stats.records)} 条消息", err=True)

    if not stats.records:
        click.echo("无数据", err=True)
        sys.exit(1)

    generator = CalendarGenerator(stats)
    out_path = generator.generate(month=month, output_path=output, open_browser=not no_open)
    click.echo(f"日历已生成：{out_path}", err=True)


@click.command(name="token-daily")
@click.option("--date", type=str, help="指定日期 YYYY-MM-DD（默认为昨天）")
@click.option("--output-dir", type=str, help="报告输出目录（默认为当前目录下的 reports/）")
@click.option("--projects-dir", type=str, help="Claude Code 项目目录")
def daily_report(date, output_dir, projects_dir):
    """生成单日 Token 用量报告"""
    from datetime import date as dt_date

    target_date = datetime.strptime(date, "%Y-%m-%d").date() if date else dt_date.today() - timedelta(days=1)
    output_path = Path(output_dir) if output_dir else None
    projects_path = Path(projects_dir) if projects_dir else None

    reporter = DailyReporter(output_dir=output_path, projects_dir=projects_path)
    report_path = reporter.generate_report_for_date(target_date)

    if report_path:
        click.echo(f"报告已生成：{report_path}", err=True)
    else:
        click.echo(f"{target_date} 无数据", err=True)


@click.command(name="token-schedule")
@click.option("--setup", is_flag=True, help="设置每日定时任务（00:30）")
@click.option("--remove", is_flag=True, help="移除定时任务")
@click.option("--run-now", is_flag=True, help="立即执行一次")
def schedule(setup, remove, run_now):
    """管理定时任务"""
    if setup:
        setup_cron_job()
    elif remove:
        remove_cron_job()
    elif run_now:
        run_daily_job()
    else:
        click.echo("请指定 --setup、--remove 或 --run-now", err=True)


@click.command(name="token-history")
@click.option("--days", type=int, default=7, help="查看最近 N 天的历史")
def history(days):
    """查看历史报告摘要"""
    reporter = DailyReporter()
    reports = reporter.get_report_history(days=days)

    if not reports:
        click.echo("无历史记录", err=True)
        return

    click.echo(f"\n最近 {len(reports)} 天 Token 使用摘要：", err=True)
    click.echo("-" * 50, err=True)

    for r in reports:
        date_str = r["date"]
        total = r["summary"]["total_tokens"]
        sessions = r["summary"]["sessions"]
        messages = r["summary"]["messages"]

        # 格式化数字
        total_str = f"{total:,}" if total < 10000 else f"{total/10000:.1f}万"

        click.echo(f"{date_str}: {total_str} tokens | {sessions} 会话 | {messages} 消息", err=True)


@click.command(name="token-server")
@click.option("--port", type=int, default=8080, help="服务器端口")
@click.option("--no-open", is_flag=True, help="不自动打开浏览器")
@click.option("--projects-dir", type=str, help="Claude Code 项目目录")
def server(port, no_open, projects_dir):
    """启动 Web 服务器查看统计仪表盘"""
    projects_path = Path(projects_dir) if projects_dir else None

    click.echo(f"启动服务器: http://localhost:{port}", err=True)
    stats_server = StatsServer(port=port, projects_dir=projects_path)
    stats_server.start(open_browser=not no_open)


@click.group()
def cli():
    """Token 统计工具"""
    pass


cli.add_command(dashboard)
cli.add_command(calendar)
cli.add_command(daily_report)
cli.add_command(schedule)
cli.add_command(history)
cli.add_command(server)

if __name__ == "__main__":
    cli()
