"""torrent 插件共用的轻量 HTML 解析工具。"""

import html
import re
from collections.abc import Iterator

ANCHOR_PATTERN = re.compile(r"<a\b(?P<attrs>[^>]*)>(?P<body>.*?)</a>", re.I | re.S)
ATTRIBUTE_PATTERN = re.compile(
    r"\b(?P<name>[\w:-]+)\s*=\s*(?P<quote>['\"])(?P<value>.*?)(?P=quote)",
    re.I | re.S,
)
ROW_PATTERN = re.compile(r"<tr\b[^>]*>.*?</tr>", re.I | re.S)
TAG_PATTERN = re.compile(r"<[^>]+>", re.S)


def plain_text(markup: str) -> str:
    """去除标签、还原实体并折叠空白。"""
    return " ".join(html.unescape(TAG_PATTERN.sub("", markup)).split())


def iter_links(markup: str) -> Iterator[tuple[str, str, str, str]]:
    """依次返回 href、title、可见文本和锚点内部 HTML。"""
    for match in ANCHOR_PATTERN.finditer(markup):
        attributes = {
            attribute.group("name").lower(): html.unescape(attribute.group("value"))
            for attribute in ATTRIBUTE_PATTERN.finditer(match.group("attrs"))
        }
        href = attributes.get("href")
        if href is not None:
            body = match.group("body")
            yield href, attributes.get("title", ""), plain_text(body), body


def iter_rows(markup: str) -> Iterator[str]:
    for match in ROW_PATTERN.finditer(markup):
        yield match.group(0)


def extract_magnet(markup: str) -> str | None:
    for href, _, _, _ in iter_links(markup):
        if href.lower().startswith("magnet:?xt=urn:btih:"):
            return href
    return None
