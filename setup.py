from setuptools import setup, find_packages

setup(
    name="token-stats",
    version="1.0.0",
    description="Claude Code Token 使用量统计工具",
    author="Your Name",
    packages=find_packages(),
    install_requires=[
        "click>=8.0",
    ],
    entry_points={
        "console_scripts": [
            "token-stats=token_stats.cli:dashboard",
            "token-calendar=token_stats.cli:calendar",
            "token-daily=token_stats.cli:daily_report",
            "token-schedule=token_stats.cli:schedule",
            "token-history=token_stats.cli:history",
            "token-server=token_stats.cli:server",
        ],
    },
    python_requires=">=3.8",
)
