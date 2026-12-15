import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fatfish_core.memory import MemoryStore
from dsh.service.whale_work_mcp import ToolError, work_checkpoint, work_search


class WorkLedgerTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'store.sqlite'
        MemoryStore(self.path)
        self.enterContext(patch.dict(os.environ, FATFISH_MEMORY_DB=str(self.path),
                                     FATFISH_WORK_SCOPE='owner-a', FATFISH_SERVICE_READONLY='0'))

    def test_read_only(self):
        before = self.path.read_bytes()
        os.environ['FATFISH_SERVICE_READONLY'] = '1'
        self.assertFalse(work_search()['items'])
        with self.assertRaises(ToolError):
            work_checkpoint('job', 1, 'running', 'test')
        self.assertEqual(before, self.path.read_bytes())

    def test_scope_and_sensitive(self):
        work_checkpoint('job', 1, 'running', 'test')
        os.environ['FATFISH_WORK_SCOPE'] = 'owner-b'
        self.assertFalse(work_search(view='history')['items'])
        for value in ['password=fixture', 'Bearer fixture', 'secret', '密码', 'x'*361]:
            with self.assertRaises(ToolError):
                work_checkpoint('job', 1, 'running', 'test', lesson=value)
        del os.environ['FATFISH_WORK_SCOPE']
        with self.assertRaises(ToolError):
            work_search()

    def test_concurrent_retry(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            values = list(pool.map(lambda _: work_checkpoint('job', 1, 'running', 'test'), range(3)))
        self.assertEqual(1, sum(not x['duplicate'] for x in values))
        for revision in [1, 3]:
            with self.assertRaises(ToolError):
                work_checkpoint('job', revision, 'waiting', 'different')

    def test_lessons(self):
        work_checkpoint('job', 1, 'running', 'test', lesson='先核对版本')
        with self.assertRaises(ToolError):
            work_checkpoint('job', 2, 'done', 'checked')
        work_checkpoint('job', 2, 'done', 'checked', evidence='local probe')
        self.assertFalse(work_search()['items'])
        self.assertEqual(1, work_search(view='history',limit=1)['next_offset'])
        self.assertEqual(1, work_search(view='lessons',query='版本')['items'][0]['revision'])
        self.assertEqual(2, work_search(view='latest')['items'][0]['revision'])


if __name__ == '__main__':
    unittest.main()
