#!/usr/bin/env python3
"""Cron 任务入口 - 由 cron 定时调用"""

import sys
from pathlib import Path

# 确保包在路径中
sys.path.insert(0, str(Path(__file__).parent.parent))

from token_stats.scheduler import run_daily_job

if __name__ == "__main__":
    run_daily_job()
