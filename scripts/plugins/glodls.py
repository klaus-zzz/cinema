"""GloDLS (glodls.site) 搜索插件。
支持按电影分类搜索 torrent，并关联标题与磁力链接。
"""

import re
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult
from ._html import iter_links, iter_rows


class Plugin(ResourcePlugin):
    name = "glodls"
    display_name = "GloDLS Torrent"
    requires_auth = False
    url = "https://glodls.site"

    def _fetch_html(self, url: str) -> str | None:
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; CinemaManager/1.0)",
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode("utf-8", errors="ignore")
        except Exception as error:
            print(f"[glodls] 搜索失败：{error}", file=sys.stderr)
            return None

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        params = urllib.parse.urlencode({"search": query, "cat": 1})
        search_html = self._fetch_html(f"{self.url}/search.php?{params}")
        if search_html is None:
            return []

        results = []
        seen_magnets = set()
        for row in iter_rows(search_html):
            links = list(iter_links(row))
            title_link = next(
                (
                    link for link in links
                    if re.fullmatch(r"/[^?#]+-f-\d+\.html", link[0], re.I)
                ),
                None,
            )
            magnet = next(
                (
                    href for href, _, _, _ in links
                    if href.lower().startswith("magnet:?xt=urn:btih:")
                ),
                None,
            )
            if title_link is None or magnet is None or magnet in seen_magnets:
                continue
            seen_magnets.add(magnet)
            _, full_title, visible_title, _ = title_link
            title = full_title or visible_title
            if len(title) < 5:
                continue
            results.append(ResourceResult(
                title=title,
                source="torrent",
                url=magnet,
                site=self.name,
            ))
            if len(results) >= 5:
                break

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        return resource.url if resource.url.lower().startswith("magnet:") else None