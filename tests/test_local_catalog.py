import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from cinema import find_best_download
from plugins.local_catalog import Plugin


class LocalCatalogPluginTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.catalog_path = Path(self.temp_dir.name) / "catalog.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_catalog(self, entries):
        self.catalog_path.write_text(
            json.dumps(entries, ensure_ascii=False),
            encoding="utf-8",
        )

    def test_按全部查询词匹配且忽略不支持的来源(self):
        self.write_catalog(
            [
                {
                    "title": "Example Movie 2160p BluRay",
                    "source": "xunlei",
                    "url": "https://pan.xunlei.com/s/example",
                },
                {
                    "title": "Example Documentary 1080p",
                    "source": "baidu",
                    "url": "https://pan.baidu.com/s/documentary",
                },
                {
                    "title": "Example Movie 8K",
                    "source": "quark",
                    "url": "https://pan.quark.cn/s/ignored",
                },
            ]
        )
        plugin = Plugin({"path": str(self.catalog_path)})

        results = plugin.search("example movie")

        self.assertEqual(1, len(results))
        self.assertEqual("xunlei", results[0].source)
        self.assertEqual("Example Movie 2160p BluRay", results[0].title)

    def test_跳过字段缺失或类型错误的目录项(self):
        self.write_catalog(
            [
                {"title": "缺少链接 4K", "source": "baidu"},
                {"title": 123, "source": "baidu", "url": "https://pan.baidu.com/s/bad"},
                {
                    "title": "Valid Movie 1080p",
                    "source": "baidu",
                    "url": "https://pan.baidu.com/s/valid",
                },
            ]
        )
        plugin = Plugin({"path": str(self.catalog_path)})

        results = plugin.search("valid")

        self.assertEqual(1, len(results))
        self.assertEqual("https://pan.baidu.com/s/valid", results[0].url)

    def test_与核心评分器集成后只返回最高质量链接(self):
        self.write_catalog(
            [
                {
                    "title": "Authorized Movie 1080p WEB-DL",
                    "source": "baidu",
                    "url": "https://pan.baidu.com/s/1080p",
                },
                {
                    "title": "Authorized Movie 2160p BluRay Dolby Vision H.265",
                    "source": "xunlei",
                    "url": "https://pan.xunlei.com/s/4k",
                },
            ]
        )
        plugin = Plugin({"path": str(self.catalog_path)})

        result = find_best_download("authorized movie", {}, plugins=[plugin])

        self.assertEqual("xunlei", result["source"])
        self.assertEqual("https://pan.xunlei.com/s/4k", result["url"])

    def test_目录文件不存在时返回空结果并写入stderr(self):
        missing_path = Path(self.temp_dir.name) / "missing.json"
        plugin = Plugin({"path": str(missing_path)})
        stderr = io.StringIO()

        with redirect_stderr(stderr):
            results = plugin.search("anything")

        self.assertEqual([], results)
        self.assertIn("读取本地目录失败", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
