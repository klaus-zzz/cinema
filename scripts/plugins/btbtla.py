"""BTBTLA (btbtla.com) 搜索插件。
支持按电影名搜索并从资源下载页提取磁力链接。
"""

import re
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult, extract_size
from ._html import extract_magnet, iter_links, plain_text


class Plugin(ResourcePlugin):
    name = "btbtla"
    display_name = "BT影视"
    requires_auth = False
    url = "https://www.btbtla.com"

    def _fetch_html(self, url: str, action: str) -> str | None:
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; CinemaManager/1.0)",
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode("utf-8", errors="ignore")
        except Exception as error:
            print(f"[btbtla] {action}失败：{error}", file=sys.stderr)
            return None

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        encoded_query = urllib.parse.quote(query, safe="")
        search_html = self._fetch_html(
            f"{self.url}/search/{encoded_query}",
            "搜索",
        )
        if search_html is None:
            return []

        detail_candidates = []
        seen_details = set()
        for detail_path, title, text, _ in iter_links(search_html):
            if not re.fullmatch(r"/detail/[^/?#]+\.html", detail_path, re.I):
                continue
            detail_url = urllib.parse.urljoin(self.url, detail_path)
            if detail_url in seen_details:
                continue
            seen_details.add(detail_url)
            detail_candidates.append((detail_url, title or text))

        normalized_query = " ".join(query.split()).casefold()
        exact_details = [
            candidate for candidate in detail_candidates
            if " ".join(candidate[1].split()).casefold() == normalized_query
        ]
        if exact_details:
            detail_candidates = exact_details

        results = []
        seen_downloads = set()
        for detail_url, _ in detail_candidates:
            detail_html = self._fetch_html(detail_url, "详情页请求")
            if detail_html is None:
                continue

            for download_path, title, text, body in iter_links(detail_html):
                if not re.fullmatch(r"/tdown/[^/?#]+\.html", download_path, re.I):
                    continue
                download_url = urllib.parse.urljoin(self.url, download_path)
                if download_url in seen_downloads:
                    continue
                seen_downloads.add(download_url)
                heading = re.search(
                    r"<h4\b[^>]*>(.*?)(?:<span\b|</h4>)",
                    body,
                    re.I | re.S,
                )
                resource_title = plain_text(heading.group(1)) if heading else (title or text)
                if not resource_title:
                    continue
                results.append(ResourceResult(
                    title=resource_title,
                    source="torrent",
                    url=download_url,
                    size=extract_size(plain_text(body)),
                    site=self.name,
                ))
                if len(results) >= 5:
                    return results

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        if resource.url.lower().startswith("magnet:"):
            return resource.url
        if not resource.url.startswith(f"{self.url}/tdown/"):
            return None
        download_html = self._fetch_html(resource.url, "下载页请求")
        return extract_magnet(download_html) if download_html is not None else None