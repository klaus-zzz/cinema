"""使用 TMDb 发现电影，并通过 OMDb 的 IMDb 评分筛选候选。"""

import json
import math
import os
import re
import urllib.parse
import urllib.request


class RecommendationError(RuntimeError):
    """推荐服务配置、请求或数据错误。"""


def _request_json(base_url: str, params: dict, service: str, opener) -> dict:
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "CinemaManager/1.0",
    })
    try:
        with opener(request, timeout=15) as response:
            body = response.read()
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        payload = json.loads(body)
    except Exception:
        # 上游异常通常包含带 API Key 的完整 URL，不能直接向 stderr 透传。
        raise RecommendationError(f"{service} 请求失败。") from None
    if not isinstance(payload, dict):
        raise RecommendationError(f"{service} 返回了无效数据。")
    return payload


class TMDbClient:
    """TMDb v3 电影分类、发现与片名解析客户端。"""

    def __init__(self, api_key: str, opener=None):
        if not isinstance(api_key, str) or not api_key.strip():
            raise RecommendationError("TMDb API Key 未配置。")
        self.api_key = api_key.strip()
        self.opener = opener or urllib.request.urlopen

    def list_genres(self, language: str = "zh-CN") -> list[dict]:
        payload = _request_json(
            "https://api.themoviedb.org/3/genre/movie/list",
            {"api_key": self.api_key, "language": language},
            "TMDb",
            self.opener,
        )
        genres = payload.get("genres")
        if not isinstance(genres, list):
            raise RecommendationError("TMDb 返回了无效的电影类型列表。")
        return [genre for genre in genres if isinstance(genre, dict)]

    def discover_movies(
        self,
        genre_id: int,
        language: str = "zh-CN",
        page: int = 1,
        limit: int = 10,
    ) -> list[dict]:
        payload = _request_json(
            "https://api.themoviedb.org/3/discover/movie",
            {
                "api_key": self.api_key,
                "with_genres": genre_id,
                "sort_by": "vote_count.desc",
                "include_adult": "false",
                "include_video": "false",
                "language": language,
                "page": page,
            },
            "TMDb",
            self.opener,
        )
        movies = payload.get("results")
        if not isinstance(movies, list):
            raise RecommendationError("TMDb 返回了无效的电影列表。")
        return [movie for movie in movies if isinstance(movie, dict)][:limit]

    def search_movies(
        self,
        query: str,
        language: str = "zh-CN",
        year: str = "",
        limit: int = 3,
    ) -> list[dict]:
        """只搜索电影条目，供明确片名解析 IMDb ID。"""
        if not isinstance(query, str) or not query.strip():
            return []
        params = {
            "api_key": self.api_key,
            "query": query.strip(),
            "include_adult": "false",
            "language": language,
            "page": 1,
        }
        if year:
            params["year"] = year
        payload = _request_json(
            "https://api.themoviedb.org/3/search/movie",
            params,
            "TMDb",
            self.opener,
        )
        movies = payload.get("results")
        if not isinstance(movies, list):
            raise RecommendationError("TMDb 返回了无效的电影搜索结果。")
        return [movie for movie in movies if isinstance(movie, dict)][:limit]

    def get_external_ids(self, movie_id: int) -> dict:
        """返回 TMDb 电影条目的外部 ID。"""
        if not isinstance(movie_id, int) or isinstance(movie_id, bool):
            return {}
        return _request_json(
            f"https://api.themoviedb.org/3/movie/{movie_id}/external_ids",
            {"api_key": self.api_key},
            "TMDb",
            self.opener,
        )


def resolve_imdb_id_from_config(
    query: str,
    config: dict,
    opener=None,
) -> str | None:
    """将明确电影片名解析为 IMDb ID；无 TMDb Key 时返回 None。"""
    if not isinstance(query, str) or not query.strip():
        return None
    normalized_query = query.strip()
    if re.fullmatch(r"tt\d{7,10}", normalized_query, re.I):
        return normalized_query.casefold()

    settings = config.get("recommendation", {}) if isinstance(config, dict) else {}
    if not isinstance(settings, dict):
        settings = {}
    tmdb_key = os.environ.get("TMDB_API_KEY") or settings.get("tmdb_api_key", "")
    if not isinstance(tmdb_key, str) or not tmdb_key.strip():
        return None

    language = settings.get("language", "zh-CN")
    if not isinstance(language, str) or not language.strip():
        language = "zh-CN"

    year_match = re.search(r"\s+((?:19|20)\d{2})\s*$", normalized_query)
    year = year_match.group(1) if year_match else ""
    title = normalized_query[:year_match.start()].strip() if year_match else normalized_query
    client = TMDbClient(tmdb_key, opener=opener)
    for movie in client.search_movies(title, language=language, year=year):
        external_ids = client.get_external_ids(movie.get("id"))
        imdb_id = external_ids.get("imdb_id")
        if isinstance(imdb_id, str) and re.fullmatch(r"tt\d{7,10}", imdb_id, re.I):
            return imdb_id.casefold()
    return None


class OMDbClient:
    """OMDb 影片详情客户端。"""

    def __init__(self, api_key: str, opener=None):
        if not isinstance(api_key, str) or not api_key.strip():
            raise RecommendationError("OMDb API Key 未配置。")
        self.api_key = api_key.strip()
        self.opener = opener or urllib.request.urlopen

    def get_movie(self, title: str, year: str = "") -> dict | None:
        params = {
            "apikey": self.api_key,
            "t": title,
            "type": "movie",
            "plot": "short",
            "r": "json",
        }
        if year:
            params["y"] = year
        payload = _request_json(
            "https://www.omdbapi.com/",
            params,
            "OMDb",
            self.opener,
        )
        if str(payload.get("Response", "True")).casefold() == "false":
            error = payload.get("Error", "")
            if isinstance(error, str) and error.strip().casefold() == "movie not found!":
                return None
            raise RecommendationError("OMDb 拒绝了请求，请检查 API Key 或调用额度。")
        return payload


def _normalize_genre(value: str) -> str:
    normalized = " ".join(value.split()).casefold()
    for suffix in ("电影类型", "类型", "电影", "片", " movies", " movie", " films", " film"):
        if normalized.endswith(suffix):
            normalized = normalized[:-len(suffix)].strip()
            break
    return normalized


def _resolve_genre_id(tmdb, genre: str, language: str) -> int:
    wanted = _normalize_genre(genre)
    languages = [language]
    if language.casefold() not in {"en", "en-us"}:
        languages.append("en-US")

    for current_language in languages:
        for item in tmdb.list_genres(current_language):
            name = item.get("name")
            genre_id = item.get("id")
            if isinstance(name, str) and _normalize_genre(name) == wanted:
                if isinstance(genre_id, int):
                    return genre_id
    raise RecommendationError(f"未知电影类型：{genre}")


def _parse_rating(value) -> float | None:
    try:
        rating = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(rating) or not 0 <= rating <= 10:
        return None
    return rating


def _parse_votes(value) -> int | None:
    if not isinstance(value, str):
        return None
    normalized = value.replace(",", "").strip()
    return int(normalized) if normalized.isdigit() else None


def recommend_movies(
    genre: str,
    min_rating: float = 7.5,
    min_votes: int = 1000,
    language: str = "zh-CN",
    page: int = 1,
    limit: int = 10,
    tmdb=None,
    omdb=None,
) -> list[dict]:
    """返回按 IMDb 评分、投票数降序排列的电影候选。"""
    if not isinstance(genre, str) or not genre.strip():
        raise RecommendationError("电影类型不能为空。")
    if not isinstance(min_rating, (int, float)) or isinstance(min_rating, bool):
        raise RecommendationError("最低评分必须是 0 到 10 的数字。")
    if not math.isfinite(float(min_rating)) or not 0 <= float(min_rating) <= 10:
        raise RecommendationError("最低评分必须在 0 到 10 之间。")
    if not isinstance(min_votes, int) or isinstance(min_votes, bool) or min_votes < 0:
        raise RecommendationError("最低投票数必须是非负整数。")
    if tmdb is None or omdb is None:
        raise RecommendationError("推荐服务客户端未配置。")

    genre_id = _resolve_genre_id(tmdb, genre.strip(), language)
    discovered = tmdb.discover_movies(
        genre_id,
        language,
        page,
        limit,
    )

    recommendations = []
    seen_imdb_ids = set()
    for candidate in discovered:
        original_title = candidate.get("original_title") or candidate.get("title")
        if not isinstance(original_title, str) or not original_title.strip():
            continue
        release_date = candidate.get("release_date", "")
        year_match = re.match(r"(19|20)\d{2}", release_date) if isinstance(release_date, str) else None
        year = year_match.group(0) if year_match else ""

        details = omdb.get_movie(original_title.strip(), year)
        if not isinstance(details, dict):
            continue
        if details.get("Type") not in (None, "movie"):
            continue
        rating = _parse_rating(details.get("imdbRating"))
        votes = _parse_votes(details.get("imdbVotes"))
        if rating is None or votes is None or rating < min_rating or votes < min_votes:
            continue

        imdb_id = details.get("imdbID", "")
        if isinstance(imdb_id, str) and imdb_id:
            if imdb_id in seen_imdb_ids:
                continue
            seen_imdb_ids.add(imdb_id)
        display_title = candidate.get("title") or details.get("Title") or original_title
        if not isinstance(display_title, str):
            display_title = original_title
        if not year:
            omdb_year = details.get("Year", "")
            year_match = re.match(r"(19|20)\d{2}", omdb_year) if isinstance(omdb_year, str) else None
            year = year_match.group(0) if year_match else ""
        overview = candidate.get("overview", "")

        recommendations.append({
            "title": display_title.strip(),
            "original_title": original_title.strip(),
            "year": year,
            "imdb_id": imdb_id if isinstance(imdb_id, str) else "",
            "imdb_rating": rating,
            "imdb_votes": votes,
            "genre": details.get("Genre", "") if isinstance(details.get("Genre", ""), str) else "",
            "overview": overview if isinstance(overview, str) else "",
            "tmdb_id": candidate.get("id"),
        })

    recommendations.sort(
        key=lambda movie: (movie["imdb_rating"], movie["imdb_votes"]),
        reverse=True,
    )
    return recommendations


def recommend_from_config(
    genre: str,
    min_rating: float,
    min_votes: int,
    config: dict,
) -> list[dict]:
    """从配置或环境变量创建客户端并获取推荐候选。"""
    settings = config.get("recommendation", {}) if isinstance(config, dict) else {}
    if not isinstance(settings, dict):
        settings = {}

    tmdb_key = os.environ.get("TMDB_API_KEY") or settings.get("tmdb_api_key", "")
    omdb_key = os.environ.get("OMDB_API_KEY") or settings.get("omdb_api_key", "")
    missing = []
    if not isinstance(tmdb_key, str) or not tmdb_key.strip():
        missing.append("TMDb")
    if not isinstance(omdb_key, str) or not omdb_key.strip():
        missing.append("OMDb")
    if missing:
        raise RecommendationError(f"需要配置 {' 和 '.join(missing)} API Key。")

    language = settings.get("language", "zh-CN")
    if not isinstance(language, str) or not language.strip():
        language = "zh-CN"
    try:
        page = max(1, int(settings.get("page", 1)))
        limit = min(20, max(1, int(settings.get("candidate_limit", 10))))
    except (TypeError, ValueError):
        raise RecommendationError("推荐配置中的 page 或 candidate_limit 无效。") from None

    return recommend_movies(
        genre,
        min_rating=min_rating,
        min_votes=min_votes,
        language=language,
        page=page,
        limit=limit,
        tmdb=TMDbClient(tmdb_key),
        omdb=OMDbClient(omdb_key),
    )
