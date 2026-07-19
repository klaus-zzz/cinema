"""内容源插件基础接口。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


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