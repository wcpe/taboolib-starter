"""用内存中的 GitHub 响应验证草稿和附件的延迟可见场景。"""

import unittest
from unittest.mock import patch

import release


class ReleaseReadbackTest(unittest.TestCase):
    def setUp(self):
        self.args = ("owner/project", "v1.0.0", "示例", "正式版", {"shared.zip": "sha256:abc"})
        self.draft = dict(name="示例", body="正式版", draft=True, prerelease=False, assets=[])
        self.asset = dict(name="shared.zip", state="uploaded", digest="sha256:abc")
        self.sleep = self.enterContext(patch.object(release.time, "sleep"))
        self.find = self.enterContext(patch.object(release, "find_release"))

    def test_刚创建的草稿在后续查询中可见(self):
        self.find.side_effect = [None, None, self.draft]
        draft, missing = release.read_after_write(*self.args)
        self.assertIs(draft, self.draft)
        self.assertEqual(missing, {"shared.zip"})
        self.assertEqual(self.sleep.call_count, 2)

    def test_上传后等待列表包含已校验附件(self):
        complete = dict(self.draft, assets=[self.asset])
        self.find.side_effect = [self.draft, complete]
        draft, missing = release.read_after_write(*self.args, uploaded=True)
        self.assertIs(draft, complete)
        self.assertFalse(missing)
        self.assertEqual(self.sleep.call_count, 1)

    def test_摘要冲突立即中止(self):
        self.find.return_value = dict(self.draft, assets=[dict(self.asset, digest="sha256:other")])
        with self.assertRaises(SystemExit):
            release.read_after_write(*self.args, uploaded=True)
        self.sleep.assert_not_called()

    def test_列表一直缺少附件时停止(self):
        self.find.return_value = self.draft
        with self.assertRaises(SystemExit):
            release.read_after_write(*self.args, uploaded=True)
        self.assertEqual(self.find.call_count, 7)
