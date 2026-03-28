"""示例：使用 Token Stats API"""

from token_stats import TokenStats, DashboardGenerator, CalendarGenerator


def main():
    # 初始化 TokenStats
    stats = TokenStats()

    # 扫描所有会话文件
    print("正在扫描会话文件...")
    stats.scan()

    # 获取汇总统计
    summary = stats.get_summary()
    print(f"\n汇总统计:")
    print(f"  总 Token 数: {summary['grand_total']:,}")
    print(f"  会话数: {summary['sessions']}")
    print(f"  消息数: {summary['messages']}")
    print(f"  统计天数: {summary['days']}")
    print(f"  日均消耗: {summary['daily_avg']:,}")

    # 获取每日统计
    daily = stats.get_daily_stats()
    print(f"\n最近5天统计:")
    for d, s in list(daily.items())[-5:]:
        print(f"  {d}: {s['total']:,} tokens ({s['sessions']} 会话)")

    # 获取模型统计
    models = stats.get_model_stats()
    print(f"\n模型使用情况:")
    for name, m in list(models.items())[:5]:
        total = m['input'] + m['cache_write'] + m['cache_read'] + m['output']
        print(f"  {name}: {total:,} tokens ({m['messages']} 消息)")

    # 生成仪表盘
    print("\n生成仪表盘...")
    dashboard_gen = DashboardGenerator(stats)
    dashboard_path = dashboard_gen.generate(open_browser=False)
    print(f"仪表盘已生成: {dashboard_path}")

    # 生成日历
    print("\n生成日历...")
    calendar_gen = CalendarGenerator(stats)
    calendar_path = calendar_gen.generate(open_browser=False)
    print(f"日历已生成: {calendar_path}")


if __name__ == "__main__":
    main()
