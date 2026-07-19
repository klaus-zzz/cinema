"""Torrentio 匿名电影 torrent 插件。

配置页用于生成可选 Addon URL；检索实际调用 /stream/movie/{imdb_id}.json。
插件只接受包含 40 位十六进制 infoHash 的结果，不处理 debrid 直链。
"""

import json
import re
import sys
import urllib.parse
import urllib.request
from typing import Optional

from . import ResourcePlugin, ResourceResult


DEFAULT_ADDON_URL = "https://torrentio.strem.fun"
IMDB_ID_PATTERN = re.compile(r"tt\d{7,10}", re.I)
INFO_HASH_PATTERN = re.compile(r"[0-9a-f]{40}", re.I)
SEEDERS_PATTERN = re.compile(r"👤\s*(\d+)")
SIZE_PATTERN = re.compile(r"💾\s*([0-9]+(?:\.[0-9]+)?\s*(?:[KMGT]i?B))", re.I)
PROVIDER_PATTERN = re.compile(r"⚙️\s*([^\r\n]+)")


def _normalize_addon_url(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        return DEFAULT_ADDON_URL
    candidate = value.strip()
    if candidate.casefold().startswith("stremio://"):
        candidate = f"https://{candidate[len('stremio://') :]}"
    try:
        parsed = urllib.parse.urlsplit(candidate)
        if (
            parsed.scheme.casefold() != "https"
            or (parsed.hostname or "").casefold() != "torrentio.strem.fun"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port is not None
            or parsed.query
            or parsed.fragment
        ):
            return DEFAULT_ADDON_URL
    except (ValueError, UnicodeError):
        return DEFAULT_ADDON_URL

    path = parsed.path.rstrip("/")
    if path.casefold().endswith("/manifest.json"):
        path = path[: -len("/manifest.json")]
    if path.casefold().endswith("/configure"):
        path = path[: -len("/configure")]
    return f"https://torrentio.strem.fun{path}".rstrip("/")


def _first_line(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return next((line.strip() for line in value.splitlines() if line.strip()), "")


class Plugin(ResourcePlugin):
    name = "torrentio"
    display_name = "Torrentio"
    requires_auth = False
    url = "https://torrentio.strem.fun/configure"

    def __init__(self, config: dict = None):
        super().__init__(config)
        self.addon_url = _normalize_addon_url(self.config.get("addon_url"))
        self._cache = {}

    def _fetch_streams(self, imdb_id: str) -> list[dict] | None:
        stream_url = f"{self.addon_url}/stream/movie/{imdb_id}.json"
        request = urllib.request.Request(stream_url, headers={
            "Accept": "application/json",
            "User-Agent": "CinemaManager/1.0",
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            # 自定义 Addon URL 可能包含私有配置，不能输出 URL 或上游异常。
            print("[torrentio] Torrentio 请求失败。", file=sys.stderr)
            return None
        streams = payload.get("streams") if isinstance(payload, dict) else None
        return streams if isinstance(streams, list) else None

    def search_by_imdb_id(
        self,
        imdb_id: str,
        page: int = 1,
    ) -> list[ResourceResult]:
        if not isinstance(imdb_id, str) or not IMDB_ID_PATTERN.fullmatch(imdb_id.strip()):
            return []
        normalized_id = imdb_id.strip().casefold()
        if normalized_id in self._cache:
            return list(self._cache[normalized_id])

        streams = self._fetch_streams(normalized_id)
        if streams is None:
            return []

        results = []
        seen_hashes = set()
        for stream in streams:
            if not isinstance(stream, dict):
                continue
            info_hash = stream.get("infoHash")
            if not isinstance(info_hash, str) or not INFO_HASH_PATTERN.fullmatch(info_hash):
                continue
            normalized_hash = info_hash.upper()
            if normalized_hash in seen_hashes:
                continue

            raw_title = stream.get("title")
            release_title = _first_line(raw_title)
            if not release_title:
                continue
            seen_hashes.add(normalized_hash)

            name_lines = (
                [line.strip() for line in stream.get("name", "").splitlines() if line.strip()]
                if isinstance(stream.get("name"), str)
                else []
            )
            quality = name_lines[1] if len(name_lines) > 1 else ""
            metadata_text = raw_title if isinstance(raw_title, str) else ""
            seeders_match = SEEDERS_PATTERN.search(metadata_text)
            size_match = SIZE_PATTERN.search(metadata_text)
            provider_match = PROVIDER_PATTERN.search(metadata_text)
            size = size_match.group(1) if size_match else ""
            extra = {"info_hash": normalized_hash}
            if seeders_match:
                extra["seeders"] = int(seeders_match.group(1))
            if provider_match:
                extra["provider"] = provider_match.group(1).strip()
            if isinstance(stream.get("fileIdx"), int):
                extra["file_index"] = stream["fileIdx"]

            magnet = (
                f"magnet:?xt=urn:btih:{normalized_hash}"
                f"&dn={urllib.parse.quote(release_title, safe='')}"
            )
            results.append(ResourceResult(
                title=release_title,
                source="torrent",
                url=magnet,
                quality=quality,
                size=size,
                site=self.name,
                extra=extra,
            ))

        self._cache[normalized_id] = list(results)
        return results

    def search(self, query: str, page: int = 1) -> list[ResourceResult]:
        if isinstance(query, str) and IMDB_ID_PATTERN.fullmatch(query.strip()):
            return self.search_by_imdb_id(query, page)
        return []

    def extract_link(self, resource: ResourceResult) -> Optional[str]:
        if isinstance(resource.url, str) and resource.url.casefold().startswith(
            "magnet:?xt=urn:btih:"
        ):
            return resource.url
        return None
