"""本地授权链接目录插件。

目录文件由用户自行维护，仅应包含有权访问和分享的百度网盘或迅雷链接。
"""

import json
import sys
from pathlib import Path
from typing import Optional

from . import ResourcePlugin, ResourceResult

REPO_DIR = Path(__file__).resolve().parents[2]
SUPPORTED_SOURCES = {"baidu", "xunlei"}


class Plugin(ResourcePlugin):
    name = "local_catalog"
    display_name = "本地授权链接目录"
    requires_auth = False
    url = "local://catalog"

    def _catalog_path(self) -> Path:
        configured_path = self.config.get("path", "catalog.json")
        path = Path(configured_path).expanduser()
        return path if path.is_absolute() else REPO_DIR / path

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        """按全部查询词匹配标题，并返回受支持的本地目录项。"""
        path = self._catalog_path()
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"[local_catalog] 读取本地目录失败：{error}", file=sys.stderr)
            return []

        if not isinstance(entries, list):
            print("[local_catalog] 目录根节点必须是 JSON 数组。", file=sys.stderr)
            return []

        query_terms = query.casefold().split()
        results = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            title = entry.get("title")
            source = entry.get("source")
            url = entry.get("url")
            if type(title) is not str or type(source) is not str or type(url) is not str:
                continue
            source = source.lower()
            if source not in SUPPORTED_SOURCES:
                continue
            if not all(term in title.casefold() for term in query_terms):
                continue
            quality = entry.get("quality", "")
            size = entry.get("size", "")
            results.append(
                ResourceResult(
                    title=title,
                    source=source,
                    url=url,
                    quality=quality if type(quality) is str else "",
                    size=size if type(size) is str else "",
                    site=self.name,
                )
            )

        return results

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        """本地目录保存最终链接，交由核心层执行严格平台校验。"""
        return resource.url
