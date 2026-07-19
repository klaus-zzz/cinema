"""365wp.top 搜索插件。"""

import json
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult


class Plugin(ResourcePlugin):
    name = "wp365"
    display_name = "365聚合内容源"
    requires_auth = False
    url = "https://pan.365wp.top"

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        params = urllib.parse.urlencode({
            "keyword": query,
            "page": str(page),
            "pageSize": "20",
        })
        url = f"{self.url}/api/interface/search?{params}"
        request = urllib.request.Request(url, headers={
            "Referer": f"{self.url}/",
            "User-Agent": "Mozilla/5.0",
        })

        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read())
        except Exception as error:
            print(f"[wp365] 搜索失败：{error}", file=sys.stderr)
            return []

        if data.get("code") != 200:
            return []

        results = []
        for item in data.get("data", {}).get("list", []):
            source = str(item.get("disk_type", "")).lower()
            results.append(ResourceResult(
                title=item.get("title", ""),
                source=source,
                url=item.get("url", ""),
                site=self.name,
                extra={
                    "raw_source": item.get("source", ""),
                    "disk_type_label": item.get("disk_type_label", ""),
                },
            ))

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        """通过内容源接口解析最终分享链接。"""
        url = f"{self.url}/api/transfer-share/transfer-share"
        payload = json.dumps({"encrypted_url": resource.url}).encode()
        request = urllib.request.Request(url, data=payload, headers={
            "Content-Type": "application/json",
            "Referer": f"{self.url}/",
            "User-Agent": "Mozilla/5.0",
        })

        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read())
        except Exception as error:
            print(f"[wp365] 链接解析失败：{error}", file=sys.stderr)
            return None

        if data.get("code") != 200:
            return None

        return data.get("data", {}).get("share_url")
