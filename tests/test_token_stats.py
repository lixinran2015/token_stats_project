"""测试 Token Stats 核心功能"""

import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

from token_stats import TokenStats, TokenRecord


class TestTokenStats(unittest.TestCase):

    def setUp(self):
        self.stats = TokenStats()

    def test_token_record(self):
        """测试 TokenRecord 数据类"""
        record = TokenRecord(
            timestamp=datetime.now(),
            date=date.today(),
            hour=12,
            model="claude-sonnet-4-6",
            project="test-project",
            is_subagent=False,
            session_id="test-session",
            input_tokens=100,
            cache_write=50,
            cache_read=25,
            output_tokens=200,
        )
        self.assertEqual(record.total_tokens, 375)

    def test_extract_project_name(self):
        """测试项目名提取"""
        path = Path("/Users/test/.claude/projects/my-project/session.jsonl")
        name = self.stats.extract_project_name(path)
        self.assertEqual(name, "my-project")

    def test_extract_project_name_global(self):
        """测试全局项目名提取"""
        path = Path("/Users/test/.claude/projects/-/session.jsonl")
        name = self.stats.extract_project_name(path)
        self.assertEqual(name, "(global)")

    @patch("pathlib.Path.rglob")
    @patch("pathlib.Path.exists")
    def test_find_jsonl_files(self, mock_exists, mock_rglob):
        """测试查找 JSONL 文件"""
        mock_exists.return_value = True
        mock_rglob.return_value = [
            Path("/test/session1.jsonl"),
            Path("/test/session2.jsonl"),
        ]

        files = self.stats.find_jsonl_files()
        self.assertEqual(len(files), 2)


class TestDashboardGenerator(unittest.TestCase):

    def setUp(self):
        self.stats = Mock(spec=TokenStats)
        self.stats.records = []
        self.stats.sessions = set()

    def test_prepare_data_empty(self):
        """测试空数据"""
        from token_stats.dashboard import DashboardGenerator

        self.stats.get_summary.return_value = {}
        generator = DashboardGenerator(self.stats)
        data = generator._prepare_data()
        self.assertEqual(data, {})


if __name__ == "__main__":
    unittest.main()
