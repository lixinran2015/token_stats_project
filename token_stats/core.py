"""核心统计逻辑 - 扫描和解析 Claude Code 会话文件"""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from typing import Iterator, Optional, List, Dict, Set, Tuple, Any


@dataclass
class TokenRecord:
    """单条 Token 使用记录"""
    timestamp: datetime
    date: date
    hour: int
    model: str
    project: str
    is_subagent: bool
    session_id: str
    input_tokens: int
    cache_write: int
    cache_read: int
    output_tokens: int

    @property
    def total_tokens(self) -> int:
        """总 Token 数"""
        return self.input_tokens + self.cache_write + self.cache_read + self.output_tokens


class TokenStats:
    """Token 统计核心类"""

    LOCAL_TZ = datetime.now(timezone.utc).astimezone().tzinfo

    def __init__(self, projects_dir: Optional[Path] = None):
        """
        初始化 TokenStats

        Args:
            projects_dir: Claude Code 项目目录，默认为 ~/.claude/projects
        """
        if projects_dir is None:
            projects_dir = Path.home() / ".claude" / "projects"
        self.projects_dir = Path(projects_dir)
        self._records: List[TokenRecord] = []
        self._sessions: Set[str] = set()

    def find_jsonl_files(self) -> List[Path]:
        """查找所有 JSONL 会话文件"""
        if not self.projects_dir.exists():
            raise FileNotFoundError(f"Projects directory not found: {self.projects_dir}")
        return list(self.projects_dir.rglob("*.jsonl"))

    @staticmethod
    def _home_noise_words() -> Set[str]:
        """从用户主目录派生噪声词"""
        parts = Path.home().parts
        noise = {"Users", "home", "Library", "Mobile", "Documents", "com", "apple", "CloudDocs"}
        noise.update(p for p in parts if p != "/")
        return noise

    def extract_project_name(self, path: Path) -> str:
        """从文件路径提取项目名称"""
        parts = path.parts
        noise = self._home_noise_words()
        try:
            idx = parts.index("projects")
            proj = parts[idx + 1]
            if proj == "-":
                return "(global)"
            segments = proj.split("-")
            meaningful = [s for s in segments if s and s not in noise]
            return "-".join(meaningful[-3:]) if meaningful else proj
        except (ValueError, IndexError):
            return str(path.parent.name)

    def scan(self, since: Optional[date] = None, until: Optional[date] = None) -> "TokenStats":
        """
        扫描所有会话文件

        Args:
            since: 起始日期
            until: 结束日期

        Returns:
            self，支持链式调用
        """
        files = self.find_jsonl_files()
        self._records, self._sessions = self._scan_files(files, since, until)
        return self

    def _scan_files(self, files: List[Path], since: Optional[date], until: Optional[date]) -> Tuple[List[TokenRecord], Set[str]]:
        """内部扫描实现"""
        records = []
        sessions_seen = set()
        errors = 0

        for filepath in files:
            project = self.extract_project_name(filepath)
            is_sub = "subagents" in filepath.parts
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            errors += 1
                            continue

                        if obj.get("type") != "assistant":
                            continue

                        msg = obj.get("message", {})
                        usage = msg.get("usage")
                        if not usage:
                            continue

                        ts_str = obj.get("timestamp")
                        if not ts_str:
                            continue

                        try:
                            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(self.LOCAL_TZ)
                        except (ValueError, TypeError):
                            continue

                        if since and ts.date() < since:
                            continue
                        if until and ts.date() > until:
                            continue

                        session_id = obj.get("sessionId", filepath.stem)
                        sessions_seen.add(session_id)

                        record = TokenRecord(
                            timestamp=ts,
                            date=ts.date(),
                            hour=ts.hour,
                            model=msg.get("model", "unknown"),
                            project=project,
                            is_subagent=is_sub,
                            session_id=session_id,
                            input_tokens=usage.get("input_tokens", 0),
                            cache_write=usage.get("cache_creation_input_tokens", 0),
                            cache_read=usage.get("cache_read_input_tokens", 0),
                            output_tokens=usage.get("output_tokens", 0),
                        )
                        records.append(record)
            except (OSError, UnicodeDecodeError):
                errors += 1

        if errors:
            print(f"(跳过 {errors} 条解析错误)", file=__import__("sys").stderr)

        return records, sessions_seen

    @property
    def records(self) -> List[TokenRecord]:
        """获取所有记录"""
        return self._records

    @property
    def sessions(self) -> Set[str]:
        """获取所有会话 ID"""
        return self._sessions

    def get_daily_stats(self) -> Dict[date, Dict[str, Any]]:
        """获取每日统计"""
        daily = defaultdict(lambda: {
            "input": 0, "cache_write": 0, "cache_read": 0, "output": 0,
            "total": 0, "sessions": set(), "messages": 0
        })

        for r in self._records:
            d = daily[r.date]
            d["input"] += r.input_tokens
            d["cache_write"] += r.cache_write
            d["cache_read"] += r.cache_read
            d["output"] += r.output_tokens
            d["total"] += r.total_tokens
            d["sessions"].add(r.session_id)
            d["messages"] += 1

        # 转换 set 为 count
        result = {}
        for d, data in daily.items():
            result[d] = {
                **data,
                "sessions": len(data["sessions"])
            }
        return dict(sorted(result.items()))

    def get_model_stats(self) -> Dict[str, Dict[str, int]]:
        """获取模型统计"""
        models = defaultdict(lambda: {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "messages": 0})
        for r in self._records:
            m = models[r.model]
            m["input"] += r.input_tokens
            m["cache_write"] += r.cache_write
            m["cache_read"] += r.cache_read
            m["output"] += r.output_tokens
            m["messages"] += 1
        return dict(sorted(models.items(), key=lambda x: -sum(x[1].values())))

    def get_hourly_stats(self) -> List[int]:
        """获取24小时统计"""
        hourly = defaultdict(int)
        for r in self._records:
            hourly[r.hour] += r.total_tokens
        return [hourly[h] for h in range(24)]

    def get_project_stats(self) -> Dict[str, Dict[str, int]]:
        """获取项目统计"""
        projects = defaultdict(lambda: {"tokens": 0, "messages": 0})
        for r in self._records:
            projects[r.project]["tokens"] += r.total_tokens
            projects[r.project]["messages"] += 1
        return dict(sorted(projects.items(), key=lambda x: -x[1]["tokens"]))

    def get_summary(self) -> Dict[str, Any]:
        """获取汇总统计"""
        if not self._records:
            return {}

        totals = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
        dates = set()

        for r in self._records:
            totals["input"] += r.input_tokens
            totals["cache_write"] += r.cache_write
            totals["cache_read"] += r.cache_read
            totals["output"] += r.output_tokens
            dates.add(r.date)

        grand_total = sum(totals.values())
        days = len(dates)

        return {
            "totals": totals,
            "grand_total": grand_total,
            "sessions": len(self._sessions),
            "messages": len(self._records),
            "days": days,
            "daily_avg": grand_total // days if days else 0,
            "date_range": (min(dates), max(dates)) if dates else None,
        }
