#!/usr/bin/env python3
"""Cinema Manager - 搜索或推荐电影，并输出可用资源。

Usage:
    cinema.py search <query>    搜索并输出一个最高质量链接
    cinema.py auto <query>      search 的兼容别名
    cinema.py recommend --genre <类型> [--min-rating <评分>] [--min-votes <票数>]
    cinema.py plugins           列出已启用插件
"""

import base64
import binascii
import importlib
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, unquote_to_bytes, urlparse

SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from plugins import ResourcePlugin, ResourceResult

CONFIG_PATHS = [
    SCRIPT_DIR.parent / "config.json",
    Path.home() / ".cinema-manager" / "config.json",
]
DEFAULT_CONFIG_PATH = SCRIPT_DIR.parent / "config.example.json"
SUPPORTED_SOURCES = {"baidu", "xunlei", "torrent"}
SUPPORTED_HOSTS = {
    "baidu": {"pan.baidu.com"},
    "xunlei": {"pan.xunlei.com"},
}


def load_config() -> dict:
    for path in [*CONFIG_PATHS, DEFAULT_CONFIG_PATH]:
        if path.exists():
            with open(path) as file:
                return json.load(file)
    return {}


def load_plugins(config: dict) -> list[ResourcePlugin]:
    plugins = []
    plugin_configs = config.get("plugins", {})
    plugin_dir = SCRIPT_DIR / "plugins"

    for file in sorted(plugin_dir.glob("*.py")):
        if file.name.startswith("_") or file.name == "base.py":
            continue
        module_name = file.stem
        plugin_config = plugin_configs.get(module_name, {})
        if not plugin_config.get("enabled", False):
            continue
        try:
            # 插件导入和初始化输出统一转到 stderr，避免污染链接输出。
            with redirect_stdout(sys.stderr):
                module = importlib.import_module(f"plugins.{module_name}")
                if hasattr(module, "Plugin"):
                    plugins.append(module.Plugin(config=plugin_config))
        except Exception as error:
            print(f"⚠️  加载插件 {module_name} 失败：{error}", file=sys.stderr)

    return plugins


# ── 质量评分 ──

SCORE_PATTERN_GROUPS = [
    [
        (r"(?<![a-z0-9])(?:4320p|8k)(?![a-z0-9])", 120),
        (r"(?<![a-z0-9])(?:2160p|4k|uhd)(?![a-z0-9])", 100),
        (r"(?<![a-z0-9])1080p(?![a-z0-9])", 50),
        (r"(?<![a-z0-9])1080i(?![a-z0-9])", 45),
        (r"(?<![a-z0-9])720p(?![a-z0-9])", 20),
        (r"(?<![a-z0-9])480p(?![a-z0-9])", 5),
    ],
    [
        (r"(?<![a-z0-9])blu[ ._-]?ray(?![a-z0-9])", 90),
        (r"(?<![a-z0-9])remux(?![a-z0-9])", 85),
        (r"(?<![a-z0-9])bd[ ._-]?rip(?![a-z0-9])", 80),
        (r"(?<![a-z0-9])web[ ._-]?dl(?![a-z0-9])", 70),
        (r"(?<![a-z0-9])web[ ._-]?rip(?![a-z0-9])", 65),
        (r"(?<![a-z0-9])hdtv(?![a-z0-9])", 40),
        (r"(?<![a-z0-9])cam(?![a-z0-9])", 5),
    ],
    [
        (r"(?<![a-z0-9])dolby[ ._-]?vision(?![a-z0-9])", 30),
        (r"(?<![a-z0-9])dv(?![a-z0-9])", 30),
        (r"(?<![a-z0-9])hdr10\+(?![a-z0-9])", 25),
        (r"(?<![a-z0-9])hdr10(?![a-z0-9])", 20),
        (r"(?<![a-z0-9])hdr(?![a-z0-9])", 15),
    ],
    [
        (r"(?<![a-z0-9])atmos(?![a-z0-9])", 15),
        (r"(?<![a-z0-9])truehd(?![a-z0-9])", 12),
        (r"(?<![a-z0-9])dts[ ._-]?hd(?![a-z0-9])", 10),
        (r"(?<![a-z0-9])dts(?![a-z0-9])", 8),
        (r"(?<![a-z0-9])e[ ._-]?ac3(?![a-z0-9])", 7),
        (r"(?<![a-z0-9])ddp(?![a-z0-9])", 7),
        (r"(?<![a-z0-9])ac3(?![a-z0-9])", 3),
        (r"(?<![a-z0-9])aac(?![a-z0-9])", 2),
    ],
    [
        (r"(?<![a-z0-9])(?:h[ ._-]?265|hevc|x265)(?![a-z0-9])", 10),
        (r"(?<![a-z0-9])(?:h[ ._-]?264|x264)(?![a-z0-9])", 5),
    ],
]
SUBTITLE_PATTERNS = [
    r"字幕",
    r"subtitle",
    r"(?<![a-z])chs(?![a-z])",
    r"(?<![a-z])cht(?![a-z])",
    r"中英",
    r"中字",
    r"双语",
]


def _score_title(title: str) -> int:
    score = 0
    normalized_title = title.lower()
    for pattern_group in SCORE_PATTERN_GROUPS:
        for pattern, value in pattern_group:
            if re.search(pattern, normalized_title):
                score += value
                break
    if any(re.search(pattern, normalized_title) for pattern in SUBTITLE_PATTERNS):
        score += 5
    return score


def score_resource(resource: ResourceResult) -> int:
    title = resource.title
    if type(title) is not str:
        raise TypeError("resource.title 必须是字符串")
    return _score_title(title)


def _is_safe_single_url_text(value: object) -> bool:
    """拒绝非纯字符串、多URL、空白、控制字符及非法百分号转义。"""
    if type(value) is not str or not value or value != value.strip():
        return False
    try:
        value.encode("ascii")
        if "\\" in value or value.count("://") != 1:
            return False
        if re.search(r"%(?![0-9a-fA-F]{2})", value):
            return False
        if any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in value):
            return False
        decoded_bytes = unquote_to_bytes(value)
        return not any(byte <= 32 or byte == 127 for byte in decoded_bytes)
    except (ValueError, UnicodeError):
        return False


def _is_safe_magnet_text(value: object) -> bool:
    """拒绝多行、控制字符、非法转义和非 magnet 查询形式。"""
    if type(value) is not str or not value or value != value.strip():
        return False
    try:
        value.encode("ascii")
        if "\\" in value or not value.lower().startswith("magnet:?"):
            return False
        if re.search(r"%(?![0-9a-fA-F]{2})", value):
            return False
        if any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in value):
            return False
        decoded_bytes = unquote_to_bytes(value)
        return not any(byte < 32 or byte == 127 for byte in decoded_bytes)
    except (ValueError, UnicodeError):
        return False


def is_supported_download_link(source: str, link: object) -> bool:
    """验证最终链接属于声明的平台、格式完整且只能占一行。"""
    if type(source) is not str:
        return False
    source = source.lower()

    if source == "torrent":
        if not _is_safe_magnet_text(link):
            return False
        try:
            parsed = urlparse(link)
            if (
                parsed.scheme.lower() != "magnet"
                or parsed.netloc
                or parsed.path
                or parsed.params
                or parsed.fragment
            ):
                return False
            exact_topics = parse_qs(
                parsed.query,
                keep_blank_values=True,
            ).get("xt", [])
            return len(exact_topics) == 1 and bool(re.fullmatch(
                r"urn:btih:(?:[0-9a-fA-F]{40}|[a-zA-Z2-7]{32})",
                exact_topics[0],
            ))
        except (ValueError, UnicodeError):
            return False

    if not _is_safe_single_url_text(link):
        return False

    try:
        parsed = urlparse(link)
        scheme = parsed.scheme.lower()

        if source == "xunlei" and scheme == "thunder":
            if parsed.query or parsed.fragment:
                return False
            payload = f"{parsed.netloc}{parsed.path}".lstrip("/")
            if not payload or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", payload):
                return False
            decoded = base64.b64decode(payload, validate=True)
            if len(decoded) <= 4 or not decoded.startswith(b"AA") or not decoded.endswith(b"ZZ"):
                return False
            inner_url = decoded[2:-2].decode("ascii")
            if not _is_safe_single_url_text(inner_url):
                return False
            inner = urlparse(inner_url)
            if inner.scheme.lower() not in {"http", "https"}:
                return False
            if not inner.hostname or inner.username is not None or inner.password is not None:
                return False
            inner.port  # 访问属性以校验端口格式和范围。
            return True

        if scheme != "https" or parsed.username is not None or parsed.password is not None:
            return False
        hostname = (parsed.hostname or "").lower()
        if parsed.port is not None:
            return False
        return hostname in SUPPORTED_HOSTS.get(source, set()) and parsed.path not in {"", "/"}
    except (ValueError, UnicodeError, binascii.Error):
        return False


def resolve_imdb_id_from_config(query: str, config: dict) -> str | None:
    """延迟导入片名解析器，保持核心搜索可独立使用。"""
    from recommendation import resolve_imdb_id_from_config as resolver
    return resolver(query, config)


def find_best_download(
    query: str,
    config: dict,
    plugins: list[ResourcePlugin] | None = None,
    resource_filter=None,
    imdb_id: str | None = None,
) -> dict | None:
    """返回最高分且能成功解析的百度、迅雷或 magnet 链接。"""
    active_plugins = load_plugins(config) if plugins is None else plugins
    candidates = []
    resolved_imdb_id = imdb_id
    imdb_resolution_attempted = imdb_id is not None

    try:
        # 插件列表本身也可能是惰性迭代器，因此整个收集阶段都隔离 stdout。
        with redirect_stdout(sys.stderr):
            for plugin in active_plugins:
                try:
                    plugin_name = plugin.name
                    display_name = plugin.display_name
                    if type(plugin_name) is not str or type(display_name) is not str:
                        raise TypeError("插件名称必须是字符串")
                except Exception as error:
                    print(f"⚠️  读取插件元数据失败：{error}", file=sys.stderr)
                    continue

                print(f"🔍 正在搜索 {display_name}...", file=sys.stderr)
                try:
                    search_by_imdb_id = getattr(plugin, "search_by_imdb_id", None)
                    if callable(search_by_imdb_id):
                        if not imdb_resolution_attempted:
                            imdb_resolution_attempted = True
                            try:
                                resolved_imdb_id = resolve_imdb_id_from_config(query, config)
                            except Exception:
                                print("⚠️  电影 IMDb ID 解析失败，继续使用其他来源。", file=sys.stderr)
                        if resolved_imdb_id:
                            results = search_by_imdb_id(resolved_imdb_id)
                        else:
                            results = plugin.search(query)
                    else:
                        results = plugin.search(query)
                    for resource in results:
                        try:
                            source_value = resource.source
                            title = resource.title
                            if type(source_value) is not str or type(title) is not str:
                                raise TypeError("候选 source/title 必须是字符串")
                            source = source_value.lower()
                            if source not in SUPPORTED_SOURCES:
                                continue
                            if resource_filter is not None and not resource_filter(resource):
                                continue
                            quality_score = _score_title(title)
                            candidates.append(
                                (
                                    quality_score,
                                    resource.size_bytes,
                                    title,
                                    source,
                                    plugin_name,
                                    resource,
                                    plugin,
                                )
                            )
                        except Exception as error:
                            print(f"⚠️  {plugin_name} 返回了畸形候选：{error}", file=sys.stderr)
                except Exception as error:
                    print(f"⚠️  {plugin_name} 搜索失败：{error}", file=sys.stderr)
    except Exception as error:
        print(f"⚠️  插件列表迭代失败：{error}", file=sys.stderr)

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)

    for score, _, title, source, plugin_name, resource, plugin in candidates:
        try:
            with redirect_stdout(sys.stderr):
                link = plugin.extract_link(resource)
                valid_link = is_supported_download_link(source, link)
        except Exception as error:
            print(f"⚠️  {plugin_name} 链接解析失败：{error}", file=sys.stderr)
            continue
        if not valid_link:
            print(f"⚠️  {plugin_name} 返回了无效或平台不匹配的链接。", file=sys.stderr)
            continue
        return {
            "title": title,
            "source": source,
            "site": plugin_name,
            "score": score,
            "url": link,
        }

    return None


# ── 命令 ──

def cmd_search(
    query: str,
    config: dict,
    plugins: list[ResourcePlugin] | None = None,
) -> dict | None:
    result = find_best_download(query, config, plugins=plugins)
    if not result:
        print("❌ 未找到可用的百度、迅雷或磁力链接。", file=sys.stderr)
        return None

    # 标准输出仅保留最终链接，便于 Agent 和脚本直接消费。
    print(result["url"])
    return result


def cmd_auto(
    query: str,
    config: dict,
    plugins: list[ResourcePlugin] | None = None,
) -> dict | None:
    """兼容旧命令；不再执行任何网盘转存或文件操作。"""
    return cmd_search(query, config, plugins=plugins)


def _resource_matches_movie(resource_title: object, movie: dict) -> bool:
    """要求资源标题明确包含推荐电影的本地片名或原片名。"""
    if not isinstance(resource_title, str):
        return False
    normalized_resource = re.sub(r"[\W_]+", " ", resource_title.casefold()).strip()
    padded_resource = f" {normalized_resource} "
    for key in ("title", "original_title"):
        value = movie.get(key)
        if not isinstance(value, str):
            continue
        normalized_title = re.sub(r"[\W_]+", " ", value.casefold()).strip()
        if normalized_title and f" {normalized_title} " in padded_resource:
            return True
    return False


def find_recommended_download(
    genre: str,
    config: dict,
    min_rating: float = 7.5,
    min_votes: int = 1000,
    plugins: list[ResourcePlugin] | None = None,
    recommender=None,
) -> dict | None:
    """按评分候选顺序搜索资源，返回第一部有可用链接的电影。"""
    if recommender is None:
        from recommendation import recommend_from_config
        recommender = recommend_from_config

    movies = recommender(genre, min_rating, min_votes, config)
    active_plugins = load_plugins(config) if plugins is None else list(plugins)

    for movie in movies:
        if not isinstance(movie, dict):
            continue
        title = movie.get("title")
        original_title = movie.get("original_title")
        year = movie.get("year", "")
        search_titles = []
        for value in (title, original_title):
            if isinstance(value, str) and value.strip() and value not in search_titles:
                search_titles.append(value)

        for search_title in search_titles:
            queries = [search_title]
            if year:
                queries.insert(0, f"{search_title} {year}")
            for query in queries:
                download = find_best_download(
                    query,
                    config,
                    plugins=active_plugins,
                    resource_filter=lambda resource: _resource_matches_movie(
                        resource.title,
                        movie,
                    ),
                    imdb_id=(
                        movie.get("imdb_id")
                        if isinstance(movie.get("imdb_id"), str) and movie.get("imdb_id")
                        else None
                    ),
                )
                if download is None:
                    continue
                if not _resource_matches_movie(download.get("title"), movie):
                    print(
                        f"⚠️  {download.get('site', 'unknown')} 返回的资源标题与推荐电影不匹配，继续回退。",
                        file=sys.stderr,
                    )
                    continue
                result = dict(movie)
                result.update({
                    "url": download["url"],
                    "source": download["source"],
                    "site": download["site"],
                    "resource_title": download["title"],
                })
                return result
    return None


def cmd_recommend(
    genre: str,
    config: dict,
    min_rating: float = 7.5,
    min_votes: int = 1000,
    plugins: list[ResourcePlugin] | None = None,
    recommender=None,
) -> dict | None:
    """推荐一部符合条件且能解析到资源链接的电影，并输出 JSON。"""
    from recommendation import RecommendationError

    try:
        result = find_recommended_download(
            genre,
            config,
            min_rating=min_rating,
            min_votes=min_votes,
            plugins=plugins,
            recommender=recommender,
        )
    except RecommendationError as error:
        print(f"❌ {error}", file=sys.stderr)
        return None

    if result is None:
        print("❌ 未找到同时满足评分要求且有可用链接的电影。", file=sys.stderr)
        return None
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return result


def cmd_plugins(config: dict):
    plugins = load_plugins(config)
    if not plugins:
        print("没有已启用的插件，请运行 scripts/setup.py 或编辑 config.json。")
        return

    print("已启用插件：")
    for plugin in plugins:
        auth = "🔑" if plugin.requires_auth else "🆓"
        print(f"  {auth} {plugin.display_name} ({plugin.name}) - {plugin.url}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    config = load_config()
    command = sys.argv[1]

    if command in {"search", "auto"}:
        query = " ".join(sys.argv[2:])
        if not query:
            print(f"Usage: cinema.py {command} <query>", file=sys.stderr)
            sys.exit(1)
        handler = cmd_auto if command == "auto" else cmd_search
        if handler(query, config) is None:
            sys.exit(2)
    elif command == "recommend":
        import argparse

        parser = argparse.ArgumentParser(
            prog="cinema.py recommend",
            description="按电影类型和 IMDb 评分推荐一部有可用资源的电影。",
        )
        parser.add_argument("--genre", required=True, help="电影类型，例如：悬疑或 Mystery")
        parser.add_argument("--min-rating", type=float, default=7.5, help="最低 IMDb 评分，默认 7.5")
        parser.add_argument("--min-votes", type=int, default=1000, help="最低 IMDb 投票数，默认 1000")
        args = parser.parse_args(sys.argv[2:])
        if not 0 <= args.min_rating <= 10:
            parser.error("--min-rating 必须在 0 到 10 之间")
        if args.min_votes < 0:
            parser.error("--min-votes 必须是非负整数")
        if cmd_recommend(
            args.genre,
            config,
            min_rating=args.min_rating,
            min_votes=args.min_votes,
        ) is None:
            sys.exit(2)
    elif command == "plugins":
        cmd_plugins(config)
    else:
        print(f"未知命令：{command}\n{__doc__}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
