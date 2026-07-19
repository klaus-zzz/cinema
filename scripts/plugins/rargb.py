"""RARBG (rargb.to) 搜索插件。
支持按电影分类搜索 torrent，并从详情页提取磁力链接。
"""

import re
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult
from ._html import extract_magnet, iter_links, iter_rows


class Plugin(ResourcePlugin):
    name = "rargb"
    display_name = "RARBG"
    requires_auth = False
    url = "https://rargb.to"

    def _fetch_html(self, url: str, action: str) -> str | None:
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; CinemaManager/1.0)",
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode("utf-8", errors="ignore")
        except Exception as error:
            print(f"[rargb] {action}失败：{error}", file=sys.stderr)
            return None

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        path = "/search/" if page <= 1 else f"/search/{page}/"
        params = urllib.parse.urlencode([
            ("search", query),
            ("category[]", "movies"),
        ])
        search_html = self._fetch_html(f"{self.url}{path}?{params}", "搜索")
        if search_html is None:
            return []

        results = []
        seen_details = set()
        for row in iter_rows(search_html):
            links = list(iter_links(row))
            if not any(href.startswith("/movies/") for href, _, _, _ in links):
                continue
            detail_link = next(
                (
                    link for link in links
                    if re.fullmatch(r"/torrent/[^/?#]+\.html", link[0], re.I)
                ),
                None,
            )
            if detail_link is None:
                continue
            detail_path, full_title, visible_title, _ = detail_link
            detail_url = urllib.parse.urljoin(self.url, detail_path)
            if detail_url in seen_details:
                continue
            seen_details.add(detail_url)
            title = full_title or visible_title
            if len(title) < 5:
                continue
            results.append(ResourceResult(
                title=title,
                source="torrent",
                url=detail_url,
                site=self.name,
            ))
            if len(results) >= 5:
                break

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        if resource.url.lower().startswith("magnet:"):
            return resource.url
        if not resource.url.startswith(f"{self.url}/torrent/"):
            return None
        detail_html = self._fetch_html(resource.url, "详情页请求")
        return extract_magnet(detail_html) if detail_html is not None else None