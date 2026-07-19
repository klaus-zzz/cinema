import importlib
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import cinema
import recommendation
from cinema import cmd_recommend, cmd_search, is_supported_download_link
from plugins import ResourceResult


IMDB_ID = "tt1375666"
INFO_HASH = "DE4049FA95B169204038C60F71FACE6F52232D4E"
RELEASE_TITLE = "Inception.2010.PROPER.2160p.BluRay.REMUX.HEVC.DTS-HD.MA.5.1-FGT"


class FakeResponse:
    def __init__(self, payload):
        if isinstance(payload, bytes):
            self.content = payload
        else:
            self.content = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.content


class RecordingOpener:
    def __init__(self, *payloads):
        self.payloads = list(payloads)
        self.requests = []

    def __call__(self, request, timeout=0):
        self.requests.append((request, timeout))
        return FakeResponse(self.payloads.pop(0))


def torrentio_plugin_class():
    return importlib.import_module("plugins.torrentio").Plugin


class TorrentioPluginTests(unittest.TestCase):
    def test_按IMDb查询并解析匿名磁力候选(self):
        payload = {
            "streams": [
                {
                    "name": "Torrentio\n4k",
                    "title": f"{RELEASE_TITLE}\n👤 21 💾 79.56 GB ⚙️ RARBG",
                    "infoHash": INFO_HASH.lower(),
                    "fileIdx": 0,
                },
                {
                    "name": "Torrentio\n4k",
                    "title": "重复候选",
                    "infoHash": INFO_HASH,
                },
                {
                    "title": "非法 hash",
                    "infoHash": "too-short",
                },
                {
                    "title": "只含 debrid 直链",
                    "url": "https://debrid.invalid/stream",
                },
            ]
        }
        calls = []

        def open_url(request, timeout=0):
            calls.append((request.full_url, timeout))
            return FakeResponse(payload)

        Plugin = torrentio_plugin_class()
        with patch("plugins.torrentio.urllib.request.urlopen", side_effect=open_url):
            plugin = Plugin()
            results = plugin.search_by_imdb_id(IMDB_ID)

        self.assertEqual(
            [("https://torrentio.strem.fun/stream/movie/tt1375666.json", 15)],
            calls,
        )
        self.assertEqual(1, len(results))
        resource = results[0]
        self.assertEqual(RELEASE_TITLE, resource.title)
        self.assertEqual("torrent", resource.source)
        self.assertEqual("torrentio", resource.site)
        self.assertEqual("79.56 GB", resource.size)
        self.assertEqual("4k", resource.quality)
        self.assertEqual(21, resource.extra["seeders"])
        self.assertEqual("RARBG", resource.extra["provider"])
        self.assertEqual(INFO_HASH, resource.extra["info_hash"])
        self.assertIn(f"xt=urn:btih:{INFO_HASH}", resource.url)
        self.assertIn("dn=Inception.2010.PROPER.2160p.BluRay.REMUX", resource.url)
        self.assertEqual(resource.url, plugin.extract_link(resource))
        self.assertTrue(is_supported_download_link("torrent", resource.url))

    def test_配置页或manifest地址会归一化为stream接口(self):
        Plugin = torrentio_plugin_class()
        cases = {
            "https://torrentio.strem.fun/configure": (
                "https://torrentio.strem.fun/stream/movie/tt1375666.json"
            ),
            "stremio://torrentio.strem.fun/providers=rarbg/manifest.json": (
                "https://torrentio.strem.fun/providers=rarbg/stream/movie/tt1375666.json"
            ),
        }

        for addon_url, expected_url in cases.items():
            with self.subTest(addon_url=addon_url):
                calls = []

                def open_url(request, timeout=0):
                    calls.append(request.full_url)
                    return FakeResponse({"streams": []})

                with patch("plugins.torrentio.urllib.request.urlopen", side_effect=open_url):
                    plugin = Plugin({"addon_url": addon_url})
                    self.assertEqual([], plugin.search_by_imdb_id(IMDB_ID))

                self.assertEqual([expected_url], calls)

    def test_请求失败不会泄露私有配置路径(self):
        Plugin = torrentio_plugin_class()
        secret = "debridoptions=not-a-real-secret"
        plugin = Plugin({
            "addon_url": f"https://torrentio.strem.fun/{secret}/manifest.json",
        })
        stderr = io.StringIO()

        def broken_urlopen(request, timeout=0):
            raise OSError(request.full_url)

        with patch("plugins.torrentio.urllib.request.urlopen", side_effect=broken_urlopen):
            with redirect_stderr(stderr):
                self.assertEqual([], plugin.search_by_imdb_id(IMDB_ID))

        self.assertIn("Torrentio", stderr.getvalue())
        self.assertNotIn(secret, stderr.getvalue())

    def test_非法IMDb_ID不会发起请求(self):
        Plugin = torrentio_plugin_class()
        with patch("plugins.torrentio.urllib.request.urlopen") as urlopen:
            self.assertEqual([], Plugin().search_by_imdb_id("Inception"))
        urlopen.assert_not_called()


class MovieIdResolutionTests(unittest.TestCase):
    def test_TMDB只搜索电影并解析IMDb_ID(self):
        opener = RecordingOpener(
            {
                "results": [
                    {
                        "id": 27205,
                        "title": "盗梦空间",
                        "original_title": "Inception",
                        "release_date": "2010-07-15",
                    }
                ]
            },
            {"id": 27205, "imdb_id": IMDB_ID},
        )
        config = {
            "recommendation": {
                "tmdb_api_key": "tmdb-test-key",
                "language": "zh-CN",
            }
        }

        with patch.dict(os.environ, {}, clear=True):
            imdb_id = recommendation.resolve_imdb_id_from_config(
                "盗梦空间",
                config,
                opener=opener,
            )

        self.assertEqual(IMDB_ID, imdb_id)
        self.assertEqual(2, len(opener.requests))
        search_request, search_timeout = opener.requests[0]
        search_url = urlparse(search_request.full_url)
        search_params = parse_qs(search_url.query)
        self.assertEqual("/3/search/movie", search_url.path)
        self.assertEqual(["盗梦空间"], search_params["query"])
        self.assertEqual(["false"], search_params["include_adult"])
        self.assertEqual(["zh-CN"], search_params["language"])
        self.assertEqual(15, search_timeout)

        ids_request, ids_timeout = opener.requests[1]
        ids_url = urlparse(ids_request.full_url)
        self.assertEqual("/3/movie/27205/external_ids", ids_url.path)
        self.assertEqual(["tmdb-test-key"], parse_qs(ids_url.query)["api_key"])
        self.assertEqual(15, ids_timeout)

    def test_没有TMDB_Key时返回None且IMDb_ID可直接使用(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(
                recommendation.resolve_imdb_id_from_config("盗梦空间", {})
            )
            self.assertEqual(
                IMDB_ID,
                recommendation.resolve_imdb_id_from_config(IMDB_ID.upper(), {}),
            )


class TorrentioIntegrationTests(unittest.TestCase):
    class ImdbPlugin:
        name = "torrentio"
        display_name = "Torrentio"

        def __init__(self):
            self.imdb_ids = []
            self.title_queries = []

        def search_by_imdb_id(self, imdb_id, page=1):
            self.imdb_ids.append(imdb_id)
            return [ResourceResult(
                RELEASE_TITLE,
                "torrent",
                f"magnet:?xt=urn:btih:{INFO_HASH}&dn={RELEASE_TITLE}",
                site="torrentio",
            )]

        def search(self, query, page=1):
            self.title_queries.append(query)
            return []

        def extract_link(self, resource):
            return resource.url

    def test_明确中文片名解析IMDb后交给Torrentio(self):
        plugin = self.ImdbPlugin()
        stdout = io.StringIO()
        stderr = io.StringIO()

        with patch.object(
            cinema,
            "resolve_imdb_id_from_config",
            return_value=IMDB_ID,
            create=True,
        ) as resolver:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = cmd_search("盗梦空间", {}, plugins=[plugin])

        self.assertEqual("torrentio", result["site"])
        self.assertEqual([IMDB_ID], plugin.imdb_ids)
        self.assertEqual([], plugin.title_queries)
        resolver.assert_called_once_with("盗梦空间", {})
        self.assertEqual(result["url"] + "\n", stdout.getvalue())

    def test_推荐流程直接复用候选已有IMDb_ID(self):
        plugin = self.ImdbPlugin()
        movie = {
            "title": "盗梦空间",
            "original_title": "Inception",
            "year": "2010",
            "imdb_id": IMDB_ID,
            "imdb_rating": 8.8,
            "imdb_votes": 2811614,
            "genre": "Action, Sci-Fi, Thriller",
        }
        stdout = io.StringIO()

        with redirect_stdout(stdout):
            result = cmd_recommend(
                "科幻",
                {},
                plugins=[plugin],
                recommender=lambda genre, rating, votes, config: [movie],
            )

        self.assertEqual("torrentio", result["site"])
        self.assertEqual([IMDB_ID], plugin.imdb_ids)
        self.assertEqual([], plugin.title_queries)
        self.assertEqual(RELEASE_TITLE, result["resource_title"])
        self.assertEqual(result, json.loads(stdout.getvalue()))

    def test_没有Key时Torrentio跳过且旧插件继续搜索(self):
        torrentio = self.ImdbPlugin()

        class ExistingPlugin:
            name = "existing"
            display_name = "现有测试源"

            def __init__(self):
                self.queries = []

            def search(self, query, page=1):
                self.queries.append(query)
                return [ResourceResult(
                    "盗梦空间 2010 1080p WEB-DL",
                    "baidu",
                    "https://pan.baidu.com/s/fallback",
                )]

            def extract_link(self, resource):
                return resource.url

        existing = ExistingPlugin()
        with patch.object(
            cinema,
            "resolve_imdb_id_from_config",
            return_value=None,
            create=True,
        ):
            result = cmd_search(
                "盗梦空间",
                {},
                plugins=[torrentio, existing],
            )

        self.assertEqual("existing", result["site"])
        self.assertEqual([], torrentio.imdb_ids)
        self.assertEqual(["盗梦空间"], torrentio.title_queries)
        self.assertEqual(["盗梦空间"], existing.queries)

    def test_示例配置默认启用Torrentio(self):
        config = json.loads((ROOT_DIR / "config.example.json").read_text())
        self.assertTrue(config["plugins"]["torrentio"]["enabled"])


if __name__ == "__main__":
    unittest.main()
