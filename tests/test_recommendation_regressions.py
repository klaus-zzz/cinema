import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from cinema import cmd_recommend
from plugins import ResourceResult
from recommendation import OMDbClient, RecommendationError, TMDbClient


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
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def __call__(self, request, timeout=0):
        self.requests.append(request)
        return JsonResponse(self.payload)


class RecommendationReviewRegressionTests(unittest.TestCase):
    def test_TMDB只按类型发现而不套用IMDb阈值(self):
        opener = RecordingOpener({"results": []})
        client = TMDbClient("tmdb-secret", opener=opener)

        client.discover_movies(
            9648,
            language="zh-CN",
            page=1,
            limit=10,
        )

        params = parse_qs(urlparse(opener.requests[0].full_url).query)
        self.assertEqual(["9648"], params["with_genres"])
        self.assertNotIn("vote_average.gte", params)
        self.assertNotIn("vote_count.gte", params)
        self.assertEqual(["vote_count.desc"], params["sort_by"])

    def test_片名加年份无结果时回退到纯片名(self):
        class TitleOnlyPlugin:
            name = "title_only"
            display_name = "纯片名目录"

            def __init__(self):
                self.queries = []

            def search(self, query, page=1):
                self.queries.append(query)
                if query == "Prisoners":
                    return [ResourceResult(
                        "Prisoners 2160p BluRay",
                        "baidu",
                        "token",
                    )]
                return []

            def extract_link(self, resource):
                return "https://pan.baidu.com/s/prisoners"

        movie = {
            "title": "Prisoners",
            "original_title": "Prisoners",
            "year": "2013",
            "imdb_id": "tt1392214",
            "imdb_rating": 8.2,
            "imdb_votes": 850000,
            "genre": "Crime, Drama, Mystery",
        }
        plugin = TitleOnlyPlugin()
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = cmd_recommend(
                "悬疑",
                {},
                plugins=[plugin],
                recommender=lambda genre, rating, votes, config: [movie],
            )

        self.assertEqual("https://pan.baidu.com/s/prisoners", result["url"])
        self.assertEqual(["Prisoners 2013", "Prisoners"], plugin.queries)

    def test_OMDB影片不存在返回None(self):
        client = OMDbClient(
            "omdb-secret",
            opener=RecordingOpener({
                "Response": "False",
                "Error": "Movie not found!",
            }),
        )

        self.assertIsNone(client.get_movie("Missing Movie", "2020"))

    def test_OMDB鉴权或配额错误抛出脱敏服务错误(self):
        upstream_errors = ["Invalid API key!", "Request limit reached!"]

        for upstream_error in upstream_errors:
            with self.subTest(upstream_error=upstream_error):
                client = OMDbClient(
                    "omdb-secret",
                    opener=RecordingOpener({
                        "Response": "False",
                        "Error": upstream_error,
                    }),
                )

                with self.assertRaises(RecommendationError) as context:
                    client.get_movie("Prisoners", "2013")

                message = str(context.exception)
                self.assertIn("OMDb", message)
                self.assertNotIn("omdb-secret", message)
                self.assertNotIn(upstream_error, message)


if __name__ == "__main__":
    unittest.main()
