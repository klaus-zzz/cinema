"""内容源插件基础接口。"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


SIZE_PATTERN = re.compile(
    r"(?<![a-z0-9.])(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>[kmgt]i?b)(?![a-z0-9])",
    re.I,
)
SIZE_POWERS = {"k": 1, "m": 2, "g": 3, "t": 4}


def extract_size(value: object) -> str:
    """从标题或页面文本中提取并规范化片源大小。"""
    if type(value) is not str:
        return ""
    match = SIZE_PATTERN.search(value)
    if match is None:
        return ""
    unit = match.group("unit").casefold()
    normalized_unit = f"{unit[0].upper()}{'iB' if 'i' in unit else 'B'}"
    return f"{match.group('number')} {normalized_unit}"


def parse_size_bytes(value: object) -> int:
    """将 KB/MB/GB/TB（含二进制写法）转换为字节数用于排序。"""
    if type(value) is not str:
        return 0
    match = SIZE_PATTERN.search(value)
    if match is None:
        return 0
    try:
        return int(
            float(match.group("number"))
            * (1024 ** SIZE_POWERS[match.group("unit")[0].casefold()])
        )
    except (OverflowError, ValueError):
        return 0


@dataclass
class ResourceResult:
    """一条内容源搜索结果。"""

    title: str
    source: str                    # "baidu"、"xunlei" 或 "torrent"
    url: str                       # 直链或待解析令牌
    quality: str = ""              # "4K"、"1080p" 等
    size: str = ""
    site: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def size_bytes(self) -> int:
        return parse_size_bytes(self.size) or parse_size_bytes(self.title)

    @property
    def is_supported(self) -> bool:
        return self.source in ("baidu", "xunlei", "torrent")

    @property
    def is_cloud(self) -> bool:
        return self.source in ("baidu", "xunlei")


class ResourcePlugin(ABC):
    """内容源插件基类。"""

    name: str = ""
    display_name: str = ""
    requires_auth: bool = False
    url: str = ""

    def __init__(self, config: dict = None):
        self.config = config or {}

    @abstractmethod
    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        """搜索并返回结果列表。"""
        ...

    @abstractmethod
    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        """返回百度、迅雷或 magnet 最终链接；无法解析时返回 None。"""
        ...

    def login(self) -> bool:
        """插件需要认证时可自行实现。"""
        return True

    def __repr__(self):
        auth = "🔑" if self.requires_auth else "🆓"
        return f"{auth} {self.display_name} ({self.name})"