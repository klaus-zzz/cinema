import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from cinema import cmd_recommend
from plugins import ResourceResult
from recommendation import (
    OMDbClient,
    RecommendationError,
    TMDbClient,
    recommend_movies,
)


class JsonResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class RecordingOpener:
    def __init__(self, *payloads):
        self.payloads = list(payloads)
        self.requests = []

    def __call__(self, request, timeout=0):
        self.requests.append((request, timeout))
        return JsonResponse(self.payloads.pop(0))


class FakeTMDb:
    def __init__(self, movies, genres=None):
        self.movies = movies
        self.genres = genres or {
            "zh-CN": [{"id": 9648, "name": "悬疑"}],
            "en-US": [{"id": 9648, "name": "Mystery"}],
        }
        self.genre_languages = []
        self.discover_calls = []

    def list_genres(self, language):
        self.genre_languages.append(language)
        return self.genres.get(language, [])

    def discover_movies(self, genre_id, language, page, limit):
        self.discover_calls.append({
            "genre_id": genre_id,
            "language": language,
            "page": page,
            "limit": limit,
        })
        return self.movies


class FakeOMDb:
    def __init__(self, movies):
        self.movies = movies
        self.calls = []

    def get_movie(self, title, year):
        self.calls.append((title, year))
        return self.movies.get(title)


class RecommendationTests(unittest.TestCase):
    def test_按中文类型发现并用IMDb评分和票数筛选排序(self):
        tmdb = FakeTMDb([
            {
                "id": 1,
                "title": "小众高分片",
                "original_title": "Tiny Mystery",
                "release_date": "2020-01-01",
                "overview": "投票数过少。",
            },
            {
                "id": 2,
                "title": "囚徒",
                "original_title": "Prisoners",
                "release_date": "2013-09-20",
                "overview": "失踪案。",
            },
            {
                "id": 3,
                "title": "消失的爱人",
                "original_title": "Gone Girl",
                "release_date": "2014-10-03",
                "overview": "失踪谜案。",
            },
            {
                "id": 4,
                "title": "低分片",
                "original_title": "Low Rated Mystery",
                "release_date": "2019-01-01",
                "overview": "评分不足。",
            },
        ])
        omdb = FakeOMDb({
            "Tiny Mystery": {
                "Response": "True", "Title": "Tiny Mystery", "Year": "2020",
                "imdbID": "tt0000001", "imdbRating": "9.6", "imdbVotes": "42",
                "Genre": "Mystery",
            },
            "Prisoners": {
                "Response": "True", "Title": "Prisoners", "Year": "2013",
                "imdbID": "tt1392214", "imdbRating": "8.2", "imdbVotes": "850,000",
                "Genre": "Crime, Drama, Mystery",
            },
            "Gone Girl": {
                "Response": "True", "Title": "Gone Girl", "Year": "2014",
                "imdbID": "tt2267998", "imdbRating": "8.1", "imdbVotes": "1,100,000",
                "Genre": "Drama, Mystery, Thriller",
            },
            "Low Rated Mystery": {
                "Response": "True", "Title": "Low Rated Mystery", "Year": "2019",
                "imdbID": "tt0000004", "imdbRating": "7.9", "imdbVotes": "50,000",
                "Genre": "Mystery",
            },
        })

        movies = recommend_movies(
            "悬疑片",
            min_rating=8.0,
            min_votes=1000,
            language="zh-CN",
            limit=10,
            tmdb=tmdb,
            omdb=omdb,
        )

        self.assertEqual(["囚徒", "消失的爱人"], [movie["title"] for movie in movies])
        self.assertEqual(8.2, movies[0]["imdb_rating"])
        self.assertEqual(850000, movies[0]["imdb_votes"])
        self.assertEqual("tt1392214", movies[0]["imdb_id"])
        self.assertEqual("2013", movies[0]["year"])
        self.assertEqual(["zh-CN"], tmdb.genre_languages)
        self.assertEqual({
            "genre_id": 9648,
            "language": "zh-CN",
            "page": 1,
            "limit": 10,
        }, tmdb.discover_calls[0])

    def test_本地类型无匹配时使用英文官方类型列表(self):
        tmdb = FakeTMDb(
            [],
            genres={
                "zh-CN": [{"id": 9648, "name": "悬疑"}],
                "en-US": [{"id": 9648, "name": "Mystery"}],
            },
        )

        movies = recommend_movies(
            "mystery",
            tmdb=tmdb,
            omdb=FakeOMDb({}),
        )

        self.assertEqual([], movies)
        self.assertEqual(["zh-CN", "en-US"], tmdb.genre_languages)
        self.assertEqual(9648, tmdb.discover_calls[0]["genre_id"])

    def test_未知电影类型给出明确错误(self):
        tmdb = FakeTMDb([], genres={"zh-CN": [], "en-US": []})

        with self.assertRaisesRegex(RecommendationError, "未知电影类型"):
            recommend_movies("不存在的类型", tmdb=tmdb, omdb=FakeOMDb({}))

    def test_TMDB客户端使用电影发现接口和官方筛选参数(self):
        opener = RecordingOpener({
            "results": [
                {"id": 1, "title": "A"},
                {"id": 2, "title": "B"},
                {"id": 3, "title": "C"},
            ]
        })
        client = TMDbClient("tmdb-secret", opener=opener)

        movies = client.discover_movies(
            9648,
            language="zh-CN",
            page=2,
            limit=2,
        )

        request, timeout = opener.requests[0]
        parsed = urlparse(request.full_url)
        params = parse_qs(parsed.query)
        self.assertEqual("https", parsed.scheme)
        self.assertEqual("api.themoviedb.org", parsed.netloc)
        self.assertEqual("/3/discover/movie", parsed.path)
        self.assertEqual(["tmdb-secret"], params["api_key"])
        self.assertEqual(["9648"], params["with_genres"])
        self.assertNotIn("vote_average.gte", params)
        self.assertNotIn("vote_count.gte", params)
        self.assertEqual(["vote_count.desc"], params["sort_by"])
        self.assertEqual(["false"], params["include_adult"])
        self.assertEqual(["zh-CN"], params["language"])
        self.assertEqual(["2"], params["page"])
        self.assertEqual(15, timeout)
        self.assertEqual([1, 2], [movie["id"] for movie in movies])

    def test_OMDB客户端按片名和年份查询电影(self):
        opener = RecordingOpener({
            "Response": "True",
            "Title": "Prisoners",
            "Year": "2013",
            "Type": "movie",
            "imdbRating": "8.2",
            "imdbVotes": "850,000",
        })
        client = OMDbClient("omdb-secret", opener=opener)

        movie = client.get_movie("Prisoners", "2013")

        request, timeout = opener.requests[0]
        parsed = urlparse(request.full_url)
        params = parse_qs(parsed.query)
        self.assertEqual("https", parsed.scheme)
        self.assertEqual("www.omdbapi.com", parsed.netloc)
        self.assertEqual(["omdb-secret"], params["apikey"])
        self.assertEqual(["Prisoners"], params["t"])
        self.assertEqual(["2013"], params["y"])
        self.assertEqual(["movie"], params["type"])
        self.assertEqual(15, timeout)
        self.assertEqual("Prisoners", movie["Title"])

    def test_API错误不泄露密钥(self):
        def broken_opener(request, timeout=0):
            raise OSError(f"request failed: {request.full_url}")

        client = TMDbClient("tmdb-secret", opener=broken_opener)

        with self.assertRaises(RecommendationError) as context:
            client.list_genres("zh-CN")

        self.assertNotIn("tmdb-secret", str(context.exception))


class RecommendationCommandTests(unittest.TestCase):
    def test_recommend逐个回退到有资源的电影并输出JSON(self):
        class MoviePlugin:
            name = "fake"
            display_name = "测试源"

            def __init__(self):
                self.queries = []

            def search(self, query, page=1):
                self.queries.append(query)
                if query == "Gone Girl 2014":
                    return [ResourceResult(
                        "Gone Girl 2014 2160p BluRay",
                        "baidu",
                        "token",
                    )]
                return []

            def extract_link(self, resource):
                return "https://pan.baidu.com/s/gone-girl"

        recommendations = [
            {
                "title": "Prisoners", "original_title": "Prisoners", "year": "2013",
                "imdb_id": "tt1392214", "imdb_rating": 8.2, "imdb_votes": 850000,
                "genre": "Crime, Drama, Mystery", "overview": "失踪案。",
            },
            {
                "title": "Gone Girl", "original_title": "Gone Girl", "year": "2014",
                "imdb_id": "tt2267998", "imdb_rating": 8.1, "imdb_votes": 1100000,
                "genre": "Drama, Mystery, Thriller", "overview": "失踪谜案。",
            },
        ]

        def fake_recommender(genre, min_rating, min_votes, config):
            self.assertEqual("悬疑", genre)
            self.assertEqual(8.0, min_rating)
            self.assertEqual(1000, min_votes)
            return recommendations

        plugin = MoviePlugin()
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_recommend(
                "悬疑",
                {},
                min_rating=8.0,
                min_votes=1000,
                plugins=[plugin],
                recommender=fake_recommender,
            )

        payload = json.loads(stdout.getvalue())
        self.assertEqual("Gone Girl", payload["title"])
        self.assertEqual("2014", payload["year"])
        self.assertEqual(8.1, payload["imdb_rating"])
        self.assertEqual("https://pan.baidu.com/s/gone-girl", payload["url"])
        self.assertEqual("baidu", payload["source"])
        self.assertEqual(payload, result)
        self.assertEqual(
            ["Prisoners 2013", "Prisoners", "Gone Girl 2014"],
            plugin.queries,
        )

    def test_recommend缺少API密钥时失败且stdout为空(self):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with patch.dict(os.environ, {}, clear=True):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = cmd_recommend("悬疑", {}, plugins=[])

        self.assertIsNone(result)
        self.assertEqual("", stdout.getvalue())
        self.assertIn("TMDb", stderr.getvalue())
        self.assertIn("OMDb", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
