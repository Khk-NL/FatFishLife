from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from dsh.service.whale_activity import counts, snapshot


class ActivityTest(unittest.TestCase):
    def test_private_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "test.sqlite"
            output = Path(temp) / "owner.html"
            with closing(sqlite3.connect(db)) as conn:
                self.assertIsNone(counts(db, "wechat-owner-v1"))
                conn.executescript("""
                    CREATE TABLE whale_work_events(scope,task_id,revision,status,progress);
                    INSERT INTO whale_work_events VALUES
                    ('wechat-owner-v1','one',1,'running','secret'),
                    ('wechat-owner-v1','one',2,'done','secret'),
                    ('other','one',2,'blocked','private');
                """)
            self.assertEqual(counts(db, "wechat-owner-v1"), {"done": 1})
            script = Path(__file__).resolve().parents[1] / "dsh/service/whale_activity.py"
            subprocess.run([sys.executable, str(script), "--db", str(db), "--output", str(output)],
                           check=True)
            text = output.read_text(encoding="utf-8")
            self.assertIn("已完成<strong>1", text)
            self.assertNotRegex(text, "secret|private|<script|https?://")
            with self.assertRaises(sqlite3.OperationalError):
                snapshot(Path(temp) / "missing", "owner", output)
            self.assertFalse((Path(temp) / "missing").exists())
            self.assertEqual(output.read_text(encoding="utf-8"), text)

    def test_reject_database_as_output(self):
        with self.assertRaises(ValueError):
            snapshot(Path("db"), "owner", Path("db"))
