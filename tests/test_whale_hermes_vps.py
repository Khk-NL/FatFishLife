"""Run with the pinned upstream Hermes source on PYTHONPATH."""
from pathlib import Path
import os
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from dsh.service.whale_work_mcp import hermes_memory, ToolError


class HermesTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, HERMES_HOME=root,
                                     FATFISH_WORK_SCOPE="wechat-owner-v1", FATFISH_SERVICE_READONLY="0"))

    def test_policy(self):
        with self.assertRaises(ToolError):
            hermes_memory("add", "memory", "password=example")
        os.environ["FATFISH_SERVICE_READONLY"] = "1"
        with self.assertRaises(ToolError):
            hermes_memory("add", "user", "example")
        os.environ["FATFISH_WORK_SCOPE"] = "guest"
        with self.assertRaises(ToolError):
            hermes_memory("read", "user")

    @unittest.skipUnless(os.environ.get("WHALE_TEST_HERMES") == "1", "requires upstream Hermes")
    def test_persistence(self):
        for target in ("user", "memory"):
            self.assertTrue(hermes_memory("add", target, "fixture abc")["success"])
            self.assertIn("abc", hermes_memory("read", target)["snapshot"])
            self.assertTrue(hermes_memory("replace", target, "fixture xyz", "fixture abc")["success"])
            self.assertIn("xyz", hermes_memory("read", target)["snapshot"])
            self.assertTrue(hermes_memory("remove", target, old_text="fixture xyz")["success"])
            self.assertNotIn("xyz", hermes_memory("read", target)["snapshot"])

    @unittest.skipUnless(os.name == "posix", "Linux runtime")
    def test_preview(self):
        from dsh.service.whale_preview import preview
        doc = Path(os.environ["HERMES_HOME"]) / "sample.docx"
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("word/document.xml", "<p><t>鲸鲸</t></p>")
        self.assertEqual("鲸鲸", preview(doc))
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("word/document.xml", "<!DOCTYPE text><p/>")
        self.assertFalse(preview(doc))


if __name__ == "__main__":
    unittest.main()
