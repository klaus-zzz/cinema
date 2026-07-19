"""自定义内容源插件模板。

复制为 scripts/plugins/your_site.py，实现 search() 和 extract_link()，
并仅接入你有权访问、索引和分享的内容源。
"""

import json
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult


class Plugin(ResourcePlugin):
    name = "example"
    display_name = "Example Content Source"
    requires_auth = False
    url = "https://example.com"

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        """搜索内容；source 必须是 baidu 或 xunlei。"""
        results = []

        # 示例：调用你有权使用的搜索 API。
        # params = urllib.parse.urlencode({"keyword": query, "page": str(page)})
        # request = urllib.request.Request(f"{self.url}/api/search?{params}")
        # with urllib.request.urlopen(request, timeout=15) as response:
        #     data = json.loads(response.read())
        # for item in data["results"]:
        #     results.append(ResourceResult(
        #         title=item["title"],
        #         source=item["source"],  # "baidu" 或 "xunlei"
        #         url=item["share_url"],
        #         site=self.name,
        #     ))

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        """直链可直接返回；令牌结果可在此调用授权接口解析。"""
        if resource.source in ("baidu", "xunlei") and resource.url.startswith(
            ("https://", "thunder://")
        ):
            return resource.url

        # 示例：通过你有权使用的接口解析令牌。
        # request = urllib.request.Request(
        #     f"{self.url}/api/extract",
        #     data=json.dumps({"token": resource.url}).encode(),
        #     headers={"Content-Type": "application/json"},
        # )
        # with urllib.request.urlopen(request, timeout=15) as response:
        #     data = json.loads(response.read())
        # return data.get("share_url")

        return None
