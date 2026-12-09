"""API parsing tests with canned responses (no network)."""
import http.client
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gh_data  # noqa: E402
import lc_data  # noqa: E402
import net  # noqa: E402
from net import FetchError  # noqa: E402


def calendar(total, days):
    return {"totalContributions": total,
            "weeks": [{"firstDay": days[0][0], "contributionDays": [{"date": d, "contributionCount": c} for d, c in days]}]}


def repo(name, stars, langs):
    return {"name": name, "stargazerCount": stars,
            "languages": {"edges": [{"size": s, "node": {"name": n}} for n, s in langs.items()]}}


def profile_page(nodes, has_next=False, cursor=None, total=None):
    return {"data": {"user": {
        "name": "Harsh Pipaliya", "createdAt": "2024-09-17T16:12:47Z",
        "contributionsCollection": {"contributionYears": [2026, 2025],
                                    "contributionCalendar": calendar(7, [("2026-12-08", 3), ("2026-12-09", 4)])},
        "repositories": {"totalCount": total or len(nodes),
                         "pageInfo": {"hasNextPage": has_next, "endCursor": cursor}, "nodes": nodes},
    }}}


def year_page(total, days):
    return {"data": {"user": {"contributionsCollection": {"contributionCalendar": calendar(total, days)}}}}


class GitHubParsingTests(unittest.TestCase):
    def test_profile_is_assembled_across_years_and_pages(self):
        responses = [
            profile_page([repo("hp-078", 5, {"Markdown": 1}), repo("app", 2, {"JavaScript": 100})],
                         has_next=True, cursor="c1", total=3),
            year_page(10, [("2025-12-31", 2)]),
            year_page(7, [("2026-01-01", 1)]),
            profile_page([repo("tool", 1, {"Python": 50})], total=3),
        ]
        with mock.patch.object(gh_data, "post_json", side_effect=responses) as post:
            result = gh_data.fetch_github("hp-078", "token")
        self.assertEqual(result.all_time_contributions, 17)
        self.assertEqual(result.past_year_contributions, 7)
        self.assertEqual([r.name for r in result.repos], ["app", "tool"])  # profile repo excluded
        self.assertEqual(result.stars, 3)
        self.assertEqual(result.public_repos, 3)
        self.assertEqual(result.past_year_weeks[0].total, 7)
        self.assertEqual(post.call_args_list[1].args[1]["variables"]["from"][:4], "2025")  # years in order
        self.assertEqual(post.call_args_list[0].args[2], {"Authorization": "bearer token"})

    def test_unknown_user_raises(self):
        with mock.patch.object(gh_data, "post_json", return_value={"data": {"user": None}}):
            with self.assertRaises(FetchError):
                gh_data.fetch_github("nobody", "token")


class LeetCodeParsingTests(unittest.TestCase):
    def test_counts_are_read_per_difficulty(self):
        payload = {"data": {
            "matchedUser": {"username": "hp078", "submitStatsGlobal": {"acSubmissionNum": [
                {"difficulty": "All", "count": 238}, {"difficulty": "Easy", "count": 155},
                {"difficulty": "Medium", "count": 80}, {"difficulty": "Hard", "count": 3}]}},
            "allQuestionsCount": [{"difficulty": "All", "count": 4138}, {"difficulty": "Easy", "count": 979},
                                  {"difficulty": "Medium", "count": 2160}, {"difficulty": "Hard", "count": 999}],
        }}
        with mock.patch.object(lc_data, "post_json", return_value=payload):
            stats = lc_data.fetch_leetcode("hp078")
        self.assertEqual((stats.solved, stats.total), (238, 4138))
        self.assertEqual([(d.name, d.solved, d.total) for d in stats.by_difficulty],
                         [("Easy", 155, 979), ("Medium", 80, 2160), ("Hard", 3, 999)])

    def test_unknown_user_raises(self):
        with mock.patch.object(lc_data, "post_json", return_value={"data": {"matchedUser": None}}):
            with self.assertRaises(FetchError):
                lc_data.fetch_leetcode("nobody")

    def test_changed_response_shape_becomes_fetch_error(self):
        broken = [
            {"data": None},
            {"data": {"matchedUser": {"username": "x", "submitStatsGlobal": {"acSubmissionNum": []}}}},
            {"data": {"matchedUser": {"username": "x", "submitStatsGlobal": None}, "allQuestionsCount": []}},
        ]
        for payload in broken:
            with self.subTest(payload=payload), mock.patch.object(lc_data, "post_json", return_value=payload):
                with self.assertRaises(FetchError):
                    lc_data.fetch_leetcode("x")


class PaginationGuardTests(unittest.TestCase):
    def test_a_cursor_that_does_not_advance_stops_the_loop(self):
        stuck = profile_page([repo("a", 0, {})], has_next=True, cursor="same")
        responses = [stuck, year_page(1, [("2025-01-01", 1)]), year_page(1, [("2026-01-01", 1)]), stuck]
        with mock.patch.object(gh_data, "post_json", side_effect=responses):
            with self.assertRaisesRegex(FetchError, "pagination"):
                gh_data.fetch_github("hp-078", "token")


class NetTests(unittest.TestCase):
    def _respond(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(body).encode()
        return response

    def test_graphql_errors_become_fetch_errors(self):
        with mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond({"errors": [{"message": "bad"}]})):
            with self.assertRaisesRegex(FetchError, "bad"):
                net.post_json("https://example.test", {})

    def test_http_errors_become_fetch_errors(self):
        error = urllib.error.HTTPError("https://example.test", 403, "Forbidden", {}, io.BytesIO(b""))
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(FetchError, "403"):
                net.post_json("https://example.test", {})

    def test_success_returns_parsed_json(self):
        with mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond({"data": {"ok": 1}})):
            self.assertEqual(net.post_json("https://example.test", {}), {"data": {"ok": 1}})

    def test_a_server_error_is_retried_then_succeeds(self):
        error = urllib.error.HTTPError("https://example.test", 502, "Bad Gateway", {}, io.BytesIO(b""))
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=[error, self._respond({"data": 1})]) as call, \
             mock.patch.object(net.time, "sleep") as sleep:
            self.assertEqual(net.post_json("https://example.test", {}), {"data": 1})
        self.assertEqual(call.call_count, 2)
        sleep.assert_called_once()

    def test_a_dropped_connection_is_retried_then_reported(self):
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=http.client.IncompleteRead(b"")) as call, \
             mock.patch.object(net.time, "sleep"):
            with self.assertRaises(FetchError):
                net.post_json("https://example.test", {})
        self.assertEqual(call.call_count, net.RETRIES + 1)

    def test_a_body_that_is_not_an_object_is_rejected(self):
        with mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond([1, 2])):
            with self.assertRaisesRegex(FetchError, "JSON object"):
                net.post_json("https://example.test", {})


if __name__ == "__main__":
    unittest.main()
