import base64
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from cinema import (
    cmd_auto,
    cmd_search,
    find_best_download,
    is_supported_download_link,
    score_resource,
)
from plugins import ResourceResult


class FakePlugin:
    name = "fake"
    display_name = "测试源"

    def __init__(self, results, links=None):
        self.results = results
        self.links = links or {}
        self.queries = []
        self.extracted = []

    def search(self, query, page=1):
        self.queries.append(query)
        return self.results

    def extract_link(self, resource):
        self.extracted.append(resource.url)
        return self.links.get(resource.url, resource.url)


class NoisyPlugin(FakePlugin):
    def search(self, query, page=1):
        print("插件搜索调试信息")
        return super().search(query, page)

    def extract_link(self, resource):
        print("插件解析调试信息")
        return super().extract_link(resource)


class BestDownloadTests(unittest.TestCase):
    def test_只在百度和迅雷中选择综合质量最高的结果(self):
        plugin = FakePlugin(
            [
                ResourceResult("电影 8K REMUX", "quark", "quark-token"),
                ResourceResult("电影 1080p WEB-DL", "baidu", "baidu-token"),
                ResourceResult("电影 2160p BluRay HDR Atmos HEVC 中字", "xunlei", "xunlei-token"),
            ],
            {
                "baidu-token": "https://pan.baidu.com/s/baidu-best",
                "xunlei-token": "https://pan.xunlei.com/s/xunlei-best",
            },
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("xunlei", result["source"])
        self.assertEqual("https://pan.xunlei.com/s/xunlei-best", result["url"])
        self.assertNotIn("quark-token", plugin.extracted)

    def test_最高分链接解析失败时回退到下一条可用结果(self):
        plugin = FakePlugin(
            [
                ResourceResult("电影 2160p BluRay", "xunlei", "broken-token"),
                ResourceResult("电影 1080p WEB-DL", "baidu", "working-token"),
            ],
            {
                "broken-token": None,
                "working-token": "https://pan.baidu.com/s/fallback",
            },
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("baidu", result["source"])
        self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])
        self.assertEqual(["broken-token", "working-token"], plugin.extracted)

    def test_解析结果平台不匹配时回退(self):
        plugin = FakePlugin(
            [
                ResourceResult("电影 2160p BluRay", "xunlei", "wrong-provider"),
                ResourceResult("电影 1080p WEB-DL", "baidu", "valid-provider"),
            ],
            {
                "wrong-provider": "https://pan.quark.cn/s/not-allowed",
                "valid-provider": "https://pan.baidu.com/s/fallback",
            },
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("baidu", result["source"])
        self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])

    def test_多行链接无效并回退(self):
        plugin = FakePlugin(
            [
                ResourceResult("电影 2160p BluRay", "xunlei", "multiline"),
                ResourceResult("电影 1080p WEB-DL", "baidu", "valid"),
            ],
            {
                "multiline": "https://pan.xunlei.com/s/valid\nSECOND_LINE",
                "valid": "https://pan.baidu.com/s/fallback",
            },
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])

    def test_只有夸克或其他来源时不返回链接(self):
        plugin = FakePlugin(
            [
                ResourceResult("电影 2160p", "quark", "quark-token"),
                ResourceResult("电影 2160p", "magnet", "magnet-token"),
            ]
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertIsNone(result)
        self.assertEqual([], plugin.extracted)

    def test_画质评分优先选择4K而不是1080P(self):
        four_k = ResourceResult("电影 2160p WEB-DL", "baidu", "4k")
        full_hd = ResourceResult("电影 1080p WEB-DL", "baidu", "1080p")

        self.assertGreater(score_resource(four_k), score_resource(full_hd))

    def test_所有插件聚合后同画质优先选择更大片源(self):
        events = []

        class RecordingPlugin(FakePlugin):
            def __init__(self, name, size, link):
                super().__init__([
                    ResourceResult(
                        "电影 1080p BluRay H.265",
                        "baidu",
                        link,
                        size=size,
                    )
                ])
                self.name = name
                self.display_name = name

            def search(self, query, page=1):
                events.append(f"search:{self.name}")
                return super().search(query, page)

            def extract_link(self, resource):
                events.append(f"extract:{self.name}")
                return super().extract_link(resource)

        small = RecordingPlugin(
            "small",
            "1900 MB",
            "https://pan.baidu.com/s/small",
        )
        large = RecordingPlugin(
            "large",
            "19.07 GB",
            "https://pan.baidu.com/s/large",
        )

        result = find_best_download("电影", {}, plugins=[small, large])

        self.assertEqual(["search:small", "search:large"], events[:2])
        self.assertEqual("large", result["site"])
        self.assertEqual("https://pan.baidu.com/s/large", result["url"])
        self.assertEqual("extract:large", events[2])

    def test_标题质量优先级高于片源大小(self):
        plugin = FakePlugin([
            ResourceResult(
                "电影 1080p BluRay H.265",
                "baidu",
                "large-1080p",
                size="80 GB",
            ),
            ResourceResult(
                "电影 2160p BluRay H.265",
                "xunlei",
                "small-4k",
                size="8 GB",
            ),
        ], {
            "large-1080p": "https://pan.baidu.com/s/large-1080p",
            "small-4k": "https://pan.xunlei.com/s/small-4k",
        })

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.xunlei.com/s/small-4k", result["url"])

    def test_评分正确识别杜比视界和H265且不误判Adventure(self):
        base = ResourceResult("电影 2160p", "baidu", "base")
        adventure = ResourceResult("Adventure 电影 2160p", "baidu", "adventure")
        dolby_vision = ResourceResult("电影 2160p Dolby Vision", "baidu", "dv")
        h265 = ResourceResult("电影 2160p H.265", "baidu", "h265")

        self.assertEqual(score_resource(base), score_resource(adventure))
        self.assertEqual(score_resource(base) + 30, score_resource(dolby_vision))
        self.assertEqual(score_resource(base) + 10, score_resource(h265))

    def test_search隔离插件输出且标准输出只有最终链接(self):
        plugin = NoisyPlugin(
            [ResourceResult("电影 2160p WEB-DL", "baidu", "token")],
            {"token": "https://pan.baidu.com/s/only-one"},
        )
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_search("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.baidu.com/s/only-one\n", stdout.getvalue())
        self.assertIn("插件搜索调试信息", stderr.getvalue())
        self.assertIn("插件解析调试信息", stderr.getvalue())
        self.assertEqual("https://pan.baidu.com/s/only-one", result["url"])

    def test_auto与search一样只输出一个链接(self):
        plugin = FakePlugin(
            [ResourceResult("电影 2160p WEB-DL", "xunlei", "token")],
            {"token": "https://pan.xunlei.com/s/only-one"},
        )
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_auto("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.xunlei.com/s/only-one\n", stdout.getvalue())
        self.assertEqual("https://pan.xunlei.com/s/only-one", result["url"])
    def test_惰性搜索生成器的输出也被隔离(self):
        class GeneratorPlugin(FakePlugin):
            def search(self, query, page=1):
                print("生成器迭代调试信息")
                yield ResourceResult("电影 2160p WEB-DL", "baidu", "token")

        plugin = GeneratorPlugin(
            [],
            {"token": "https://pan.baidu.com/s/generator"},
        )
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_search("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.baidu.com/s/generator\n", stdout.getvalue())
        self.assertIn("生成器迭代调试信息", stderr.getvalue())
        self.assertEqual("https://pan.baidu.com/s/generator", result["url"])

    def test_畸形候选不会阻止后续有效结果(self):
        plugin = FakePlugin(
            [
                object(),
                ResourceResult("电影 2160p WEB-DL", "baidu", "valid"),
            ],
            {"valid": "https://pan.baidu.com/s/fallback"},
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])

    def test_Unicode换行拼接链接和畸形URL都会回退(self):
        invalid_links = [
            "https://pan.xunlei.com/s/first\u2028SECOND_LINE",
            "https://pan.xunlei.com/s/first https://pan.baidu.com/s/second",
            "https://[",
        ]

        for invalid_link in invalid_links:
            with self.subTest(invalid_link=invalid_link):
                plugin = FakePlugin(
                    [
                        ResourceResult("电影 2160p BluRay", "xunlei", "invalid"),
                        ResourceResult("电影 1080p WEB-DL", "baidu", "valid"),
                    ],
                    {
                        "invalid": invalid_link,
                        "valid": "https://pan.baidu.com/s/fallback",
                    },
                )

                result = find_best_download("电影", {}, plugins=[plugin])

                self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])
    def test_插件元数据输出也不会污染stdout(self):
        class MetadataPlugin(FakePlugin):
            @property
            def name(self):
                print("插件名称调试信息")
                return "metadata"

            @property
            def display_name(self):
                print("插件显示名调试信息")
                return "元数据测试源"

        plugin = MetadataPlugin(
            [ResourceResult("电影 2160p WEB-DL", "baidu", "token")],
            {"token": "https://pan.baidu.com/s/metadata"},
        )
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_search("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.baidu.com/s/metadata\n", stdout.getvalue())
        self.assertIn("插件显示名调试信息", stderr.getvalue())
        self.assertEqual("https://pan.baidu.com/s/metadata", result["url"])

    def test_异常extra映射不会中断候选排序(self):
        class ReadFailMapping(dict):
            def __getitem__(self, key):
                raise RuntimeError("禁止读取")

        plugin = FakePlugin(
            [
                ResourceResult(
                    "电影 2160p BluRay",
                    "xunlei",
                    "token",
                    extra=ReadFailMapping(),
                )
            ],
            {"token": "https://pan.xunlei.com/s/extra"},
        )

        result = find_best_download("电影", {}, plugins=[plugin])

        self.assertEqual("https://pan.xunlei.com/s/extra", result["url"])

    def test_最终链接严格拒绝异常端口转义Unicode和伪迅雷载荷(self):
        invalid_links = [
            "https://pan.baidu.com:not-a-port/s/x",
            "https://pan.xunlei.com:99999/s/x",
            "https://pan.baidu.com/s/%",
            "https://pan.baidu.com/s/\ud800",
            "thunder://not-base64",
        ]
        invalid_thunder_payloads = [
            b"AAgarbageZZ",
            b"AAhttps://authorized.example/one\nhttps://evil.invalid/twoZZ",
            b"AA\x00https://authorized.example/fileZZ",
        ]
        invalid_links.extend(
            f"thunder://{base64.b64encode(payload).decode()}"
            for payload in invalid_thunder_payloads
        )

        class BrokenString(str):
            def strip(self, *args, **kwargs):
                raise RuntimeError("禁止 strip")

        for link in invalid_links:
            with self.subTest(link=repr(link)):
                source = "xunlei" if link.startswith(("https://pan.xunlei", "thunder://")) else "baidu"
                self.assertFalse(is_supported_download_link(source, link))
        self.assertFalse(
            is_supported_download_link(
                "baidu",
                BrokenString("https://pan.baidu.com/s/x"),
            )
        )

        thunder_payload = base64.b64encode(b"AAhttps://authorized.example/fileZZ").decode()
        self.assertTrue(is_supported_download_link("xunlei", f"thunder://{thunder_payload}"))
        self.assertTrue(is_supported_download_link("baidu", "https://pan.baidu.com/s/valid?pwd=1234"))
        self.assertTrue(is_supported_download_link("xunlei", "https://pan.xunlei.com/s/valid"))

    def test_torrent候选可返回合法magnet链接(self):
        magnet = (
            "magnet:?xt=urn:btih:3E979C3E183261623F9F390B8355CA109DCF0825"
            "&dn=Inception%202010%202160p.torrent"
            "&tr=udp%3A%2F%2Ftracker.example%3A6969%2Fannounce"
        )
        plugin = FakePlugin(
            [ResourceResult("Inception 2010 2160p BluRay DV HDR", "torrent", "token")],
            {"token": magnet},
        )

        result = find_best_download("Inception", {}, plugins=[plugin])

        self.assertEqual("torrent", result["source"])
        self.assertEqual(magnet, result["url"])
        self.assertTrue(is_supported_download_link("torrent", magnet))
        resource = ResourceResult("Inception 2010 2160p", "torrent", magnet)
        self.assertTrue(resource.is_supported)
        self.assertFalse(resource.is_cloud)

    def test_畸形magnet会被拒绝并回退到有效链接(self):
        invalid_magnets = [
            "magnet:?xt=urn:btih:too-short",
            "magnet:?dn=Inception",
            "magnet:?xt=urn:btih:3E979C3E183261623F9F390B8355CA109DCF0825\nSECOND_LINE",
            "magnet://?xt=urn:btih:3E979C3E183261623F9F390B8355CA109DCF0825",
        ]
        for magnet in invalid_magnets:
            with self.subTest(magnet=repr(magnet)):
                self.assertFalse(is_supported_download_link("torrent", magnet))

        plugin = FakePlugin(
            [
                ResourceResult("Inception 2010 2160p BluRay", "torrent", "invalid"),
                ResourceResult("Inception 2010 1080p WEB-DL", "baidu", "valid"),
            ],
            {
                "invalid": invalid_magnets[0],
                "valid": "https://pan.baidu.com/s/fallback",
            },
        )

        result = find_best_download("Inception", {}, plugins=[plugin])

        self.assertEqual("baidu", result["source"])
        self.assertEqual("https://pan.baidu.com/s/fallback", result["url"])


if __name__ == "__main__":
    unittest.main()
