"""示例：每日 Token 使用量报告"""

from datetime import date, timedelta
from token_stats import TokenStats


def daily_report(target_date: date = None):
    """生成指定日期的 Token 使用报告"""
    if target_date is None:
        target_date = date.today()

    stats = TokenStats()
    stats.scan(since=target_date, until=target_date)

    daily = stats.get_daily_stats()

    print(f"\n📊 {target_date} Token 使用报告")
    print("=" * 40)

    if target_date in daily:
        s = daily[target_date]
        print(f"总消耗: {s['total']:,} tokens")
        print(f"  - 输入: {s['input']:,}")
        print(f"  - 缓存写入: {s['cache_write']:,}")
        print(f"  - 缓存读取: {s['cache_read']:,}")
        print(f"  - 输出: {s['output']:,}")
        print(f"会话数: {s['sessions']}")
        print(f"消息数: {s['messages']}")
    else:
        print("该日期无数据")

    return stats


def weekly_report():
    """生成最近7天的 Token 使用报告"""
    end_date = date.today()
    start_date = end_date - timedelta(days=6)

    stats = TokenStats()
    stats.scan(since=start_date, until=end_date)

    summary = stats.get_summary()

    print(f"\n📈 最近7天 Token 使用报告 ({start_date} ~ {end_date})")
    print("=" * 50)
    print(f"总消耗: {summary['grand_total']:,} tokens")
    print(f"日均: {summary['daily_avg']:,} tokens")
    print(f"会话数: {summary['sessions']}")
    print(f"消息数: {summary['messages']}")

    # 按模型统计
    print("\n模型分布:")
    models = stats.get_model_stats()
    for name, m in models.items():
        total = m['input'] + m['cache_write'] + m['cache_read'] + m['output']
        pct = total / summary['grand_total'] * 100 if summary['grand_total'] else 0
        print(f"  {name}: {total:,} ({pct:.1f}%)")

    return stats


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "weekly":
        weekly_report()
    else:
        # 默认显示昨天的数据
        yesterday = date.today() - timedelta(days=1)
        daily_report(yesterday)
