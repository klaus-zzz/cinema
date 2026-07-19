import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from plugins.btbtla import Plugin as BtbtlaPlugin
from plugins.glodls import Plugin as GlodlsPlugin
from plugins.rargb import Plugin as RargbPlugin


class FakeResponse:
    def __init__(self, content: str):
        self.content = content.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.content


def fake_urlopen(pages: dict[str, str], calls: list[str]):
    def open_url(request, timeout=15):
        url = request.full_url
        calls.append(url)
        if url not in pages:
            raise AssertionError(f"未配置的请求：{url}")
        return FakeResponse(pages[url])

    return open_url


class TorrentPluginTests(unittest.TestCase):
    def test_btbtla按电影名搜索并经详情页和tdown提取magnet(self):
        search_url = "https://www.btbtla.com/search/%E6%B5%81%E6%B5%AA%E5%9C%B0%E7%90%83"
        detail_url = "https://www.btbtla.com/detail/5348894.html"
        download_url = "https://www.btbtla.com/tdown/842278540.html"
        magnet = "magnet:?xt=urn:btih:3586377c722927d7586f13512e72f98cba7d9f7f"
        pages = {
            search_url: """
                <a href="/" title="首页">首页</a>
                <a href="/detail/1195072.html" title="流浪地球2"><i></i></a>
                <a href="/detail/5348894.html" title="流浪地球"><i></i></a>
                <a href="/detail/5348894.html" title="流浪地球"><img></a>
            """,
            detail_url: """
                <a class="module-row-text copy" href="/tdown/842278540.html"
                   title="《流浪地球》流浪地球.2019.CHN.BluRay.2160p.DoVi.HDR.x265.torrent">
                    <div class="module-row-title">
                        <h4>流浪地球.2019.CHN.BluRay.2160p.DoVi.HDR.x265<span>[19.07GB]</span></h4>
                    </div>
                </a>
            """,
            download_url: f'<a href="{magnet}" title="磁力链接">下载</a>',
        }
        calls = []

        with patch(
            "plugins.btbtla.urllib.request.urlopen",
            side_effect=fake_urlopen(pages, calls),
        ):
            plugin = BtbtlaPlugin()
            results = plugin.search("流浪地球")
            self.assertEqual([search_url, detail_url], calls)
            self.assertEqual(1, len(results))
            self.assertEqual("流浪地球.2019.CHN.BluRay.2160p.DoVi.HDR.x265", results[0].title)
            self.assertEqual("torrent", results[0].source)
            self.assertEqual("19.07 GB", results[0].size)
            self.assertEqual(download_url, results[0].url)
            self.assertEqual(magnet, plugin.extract_link(results[0]))

        self.assertEqual([search_url, detail_url, download_url], calls)

    def test_glodls限定电影分类并逐行关联完整标题和magnet(self):
        search_url = "https://glodls.site/search.php?search=Inception&cat=1"
        magnet_1080p = (
            "magnet:?xt=urn:btih:5D1EF7452CCFBD46F5E8265EAB372A083F3BF0CA"
            "&dn=Inception.2010.1080p.torrent"
        )
        magnet_2160p = (
            "magnet:?xt=urn:btih:3E979C3E183261623F9F390B8355CA109DCF0825"
            "&dn=Inception.2010.2160p.torrent"
        )
        pages = {
            search_url: f"""
                <a href="/browse.php">Torrents</a>
                <a href="magnet:?xt=urn:btih:0000000000000000000000000000000000000000">导航磁力</a>
                <table>
                  <tr class='t-row'>
                    <td><a href="/search.php?cat=1">Movies</a></td>
                    <td><a title="Inception 2010 1080p BluRay H265"
                      href="/inception-2010-1080p-bluray-h265-f-12230355.html"><b>Inception 2010...</b></a></td>
                    <td><a rel='nofollow' href="{magnet_1080p.replace('&', '&amp;')}">Magnet</a></td>
                  </tr>
                  <tr class="t-row">
                    <td><a href="/search.php?cat=1">Movies</a></td>
                    <td><a title="Inception 2010 2160p BluRay DV HDR H265"
                      href="/inception-2010-2160p-bluray-dv-hdr-h265-f-12230246.html"><b>Inception 2010...</b></a></td>
                    <td><a href="{magnet_2160p.replace('&', '&amp;')}">Magnet</a></td>
                  </tr>
                </table>
            """,
        }
        calls = []

        with patch(
            "plugins.glodls.urllib.request.urlopen",
            side_effect=fake_urlopen(pages, calls),
        ):
            plugin = GlodlsPlugin()
            results = plugin.search("Inception")

        self.assertEqual([search_url], calls)
        self.assertEqual(
            [
                "Inception 2010 1080p BluRay H265",
                "Inception 2010 2160p BluRay DV HDR H265",
            ],
            [result.title for result in results],
        )
        self.assertEqual([magnet_1080p, magnet_2160p], [result.url for result in results])
        self.assertTrue(all(result.source == "torrent" for result in results))
        self.assertEqual(magnet_1080p, plugin.extract_link(results[0]))

    def test_rargb按电影名和电影分类搜索并从详情页提取magnet(self):
        search_url = (
            "https://rargb.to/search/?search=Inception&category%5B%5D=movies"
        )
        detail_url = (
            "https://rargb.to/torrent/"
            "inception-2010-ita-eng-uhdrip-hdr-hevc-2160p-mkv-6601030.html"
        )
        magnet = (
            "magnet:?xt=urn:btih:0BF43FE14791D79209EF02E53514F084222BA440"
            "&dn=Inception.2010.2160p.mkv"
        )
        pages = {
            search_url: f"""
                <div class="recommended">
                  <a href="/torrent/unrelated-1080p-1.html">推荐资源</a>
                </div>
                <table>
                  <tr class="lista2">
                    <td><a href="/games/pc-game/">Games</a></td>
                    <td><a href="/torrent/lennas-inception-game-2.html"
                      title="Lenna's Inception">Lenna's Inception</a></td>
                  </tr>
                  <tr class="lista2">
                    <td><a href="/movies/uhd/">UHD</a></td>
                    <td><a href="/torrent/inception-2010-ita-eng-uhdrip-hdr-hevc-2160p-mkv-6601030.html"
                      title="Inception.2010.ITA.ENG.UHDrip.HDR.HEVC.2160p.mkv">
                      Inception.2010.ITA.ENG.UHDrip.HDR.HEVC.2160p.mkv</a></td>
                    <td><a href="/movies/">Movies</a></td>
                  </tr>
                </table>
            """,
            detail_url: f'<a href="{magnet.replace("&", "&amp;")}">Torrent</a>',
        }
        calls = []

        with patch(
            "plugins.rargb.urllib.request.urlopen",
            side_effect=fake_urlopen(pages, calls),
        ):
            plugin = RargbPlugin()
            results = plugin.search("Inception")
            self.assertEqual([search_url], calls)
            self.assertEqual(1, len(results))
            self.assertEqual(
                "Inception.2010.ITA.ENG.UHDrip.HDR.HEVC.2160p.mkv",
                results[0].title,
            )
            self.assertEqual("torrent", results[0].source)
            self.assertEqual(detail_url, results[0].url)
            self.assertEqual(magnet, plugin.extract_link(results[0]))

        self.assertEqual([search_url, detail_url], calls)


if __name__ == "__main__":
    unittest.main()
