"""RARBG (rargb.to) 搜索插件。
支持搜索 torrent 并尝试提取百度/迅雷分享链接。
"""

import re
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult


class Plugin(ResourcePlugin):
    name = "rargb"
    display_name = "RARBG"
    requires_auth = False
    url = "https://rargb.to"

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        params = urllib.parse.urlencode({"search": query})
        search_url = f"{self.url}/torrents.php?{params}"
        request = urllib.request.Request(search_url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; CinemaManager/1.0)",
        })

        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                html = response.read().decode("utf-8", errors="ignore")
        except Exception as error:
            print(f"[rargb] 搜索失败：{error}", file=sys.stderr)
            return []

        results = []
        pattern = re.compile(r'<a href="(/torrent/[^"]+)"[^>]*>([^<]+)</a>', re.I)
        for match in pattern.finditer(html):
            _, title = match.groups()
            if not title or len(title.strip()) < 5:
                continue
            baidu_match = re.search(r'(https?://pan\.baidu\.com/s/[^\s"\'<]+)', html)
            xunlei_match = re.search(r'(https?://pan\.xunlei\.com/s/[^\s"\'<]+)', html)
            url = baidu_match.group(1) if baidu_match else (xunlei_match.group(1) if xunlei_match else None)
            if url:
                source = "baidu" if "baidu" in url else "xunlei"
                results.append(ResourceResult(
                    title=title.strip(),
                    source=source,
                    url=url,
                    site=self.name,
                ))
                if len(results) >= 5:
                    break
                continue

            magnet_match = re.search(r'(magnet:\?xt=urn:btih:[^"\s]+)', html)
            if magnet_match:
                results.append(ResourceResult(
                    title=title.strip(),
                    source="torrent",
                    url=magnet_match.group(1),
                    site=self.name,
                ))
                if len(results) >= 5:
                    break

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        return resource.url