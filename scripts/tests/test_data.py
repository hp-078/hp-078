"""API parsing tests with canned responses (no network)."""
import http.client
import io
import json
import os
import sys
import unittest
import urllib.error
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codolio_data  # noqa: E402
import npm_data  # noqa: E402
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


def codolio_entry(platform, solved):
    return {"platform": platform, "totalQuestionStats": None if solved is None else {"totalQuestionCounts": solved}}


def codolio_payload(entries, success=True):
    return {"status": {"success": success, "code": 200},
            "data": {"id": 1, "userDetails": {"id": "someone@example.test"},  # personal fields exist; never read
                     "platformProfiles": {"userId": 1, "platformProfiles": entries}}}


class CodolioParsingTests(unittest.TestCase):
    def fetch(self, payload):
        with mock.patch.object(codolio_data, "get_json", return_value=payload) as get:
            return codolio_data.fetch_codolio("hp-078"), get

    def test_counts_are_read_per_platform_most_solved_first(self):
        stats, get = self.fetch(codolio_payload([
            codolio_entry("leetcode", 210), codolio_entry("geeksforgeeks", 18),
            codolio_entry("hackerrank", 88), codolio_entry("codeforces", 0), codolio_entry("newsite", None),
        ]))
        self.assertEqual([(p.name, p.solved) for p in stats.platforms],
                         [("LeetCode", 210), ("HackerRank", 88), ("GeeksforGeeks", 18)])
        self.assertEqual(stats.total, 316)
        self.assertIn("userKey=hp-078", get.call_args.args[0])

    def test_unknown_platform_gets_a_readable_name(self):
        stats, _ = self.fetch(codolio_payload([codolio_entry("newsite", 3)]))
        self.assertEqual(stats.platforms[0].name, "Newsite")

    def test_failure_status_and_changed_shapes_become_fetch_errors(self):
        for payload in (codolio_payload([], success=False), {"data": None}, {"status": {"success": True}},
                        codolio_payload([{"no_platform": 1}])):
            with self.subTest(payload=payload), self.assertRaises(FetchError):
                self.fetch(payload)

    def test_an_empty_profile_is_refused_so_the_previous_card_stays(self):
        for entries in (None, [], [codolio_entry("leetcode", 0)]):
            with self.subTest(entries=entries), self.assertRaises(FetchError):
                self.fetch(codolio_payload(entries))

    def test_counts_must_be_whole_numbers_and_bad_values_never_reach_the_message(self):
        for bad in (float("inf"), "abc@x.com", True, 2.5, -3):
            with self.subTest(bad=bad), self.assertRaises(FetchError) as caught:
                self.fetch(codolio_payload([codolio_entry("leetcode", 5), codolio_entry("hackerrank", bad)]))
            self.assertNotIn("abc@x.com", str(caught.exception))
            self.assertNotIn("inf", str(caught.exception).lower().replace("info", ""))

    def test_a_digit_string_count_is_accepted(self):
        stats, _ = self.fetch(codolio_payload([codolio_entry("leetcode", "42")]))
        self.assertEqual(stats.total, 42)

    def test_aliases_of_one_platform_merge_into_one_row(self):
        stats, _ = self.fetch(codolio_payload([codolio_entry("codestudio", 4), codolio_entry("code360", 6)]))
        self.assertEqual([(p.name, p.solved) for p in stats.platforms], [("Code360", 10)])

    def test_unknown_platform_names_are_tidied_and_bounded(self):
        stats, _ = self.fetch(codolio_payload([codolio_entry("CODING_NINJAS", 3), codolio_entry("x" * 80, 1)]))
        names = [p.name for p in stats.platforms]
        self.assertEqual(names[0], "Coding Ninjas")
        self.assertLessEqual(len(names[1]), 16)

    def test_live_count_only_ever_raises_a_platform(self):
        stats = codolio_data.SolvingStats("x", (codolio_data.Platform("leetcode", "LeetCode", 210),
                                                codolio_data.Platform("hackerrank", "HackerRank", 300)))
        topped = codolio_data.with_live_count(stats, "leetcode", 238)
        self.assertEqual([(p.key, p.solved) for p in topped.platforms], [("hackerrank", 300), ("leetcode", 238)])
        stale = codolio_data.with_live_count(stats, "leetcode", 100)
        self.assertEqual(dict((p.key, p.solved) for p in stale.platforms)["leetcode"], 210)

    def test_live_count_adds_a_platform_codolio_does_not_track(self):
        stats = codolio_data.SolvingStats("x", ())
        self.assertEqual(codolio_data.with_live_count(stats, "leetcode", 5).total, 5)
        self.assertEqual(codolio_data.with_live_count(stats, "leetcode", 0).platforms, ())


class NpmTotalTests(unittest.TestCase):
    TODAY = date(2026, 12, 9)
    FIRST = date(2015, 1, 10)  # npm's download counts begin here
    POINT = "https://api.npmjs.org/downloads/point/"

    def fetch(self, answer=lambda url: {"downloads": 1}, package="easegit-cli", today=TODAY):
        urls = []

        def get_json(url, timeout):
            urls.append(url)
            return answer(url)

        with mock.patch.object(npm_data, "get_json", side_effect=get_json):
            return npm_data.fetch_npm_total(package, today), urls

    def spans(self, urls):
        pairs = [url.removeprefix(self.POINT).split("/")[0].split(":") for url in urls]
        return [(date.fromisoformat(a), date.fromisoformat(b)) for a, b in pairs]

    def test_every_day_npm_has_counted_is_summed_once(self):
        total, urls = self.fetch()
        spans = self.spans(urls)
        self.assertEqual((total.package, total.downloads), ("easegit-cli", len(urls)))
        self.assertEqual((spans[0][0], spans[-1][1]), (self.FIRST, self.TODAY))
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertEqual(start - end, timedelta(days=1))  # no gap, no overlap
        self.assertTrue(all(end - start < timedelta(days=365) for start, end in spans))  # npm allows 18 months
        self.assertTrue(all(url.endswith("/easegit-cli") for url in urls))

    def test_window_edges(self):
        for days, requests in ((0, 1), (364, 1), (365, 2), (366, 2), (729, 2), (730, 3)):
            with self.subTest(days=days):
                _, urls = self.fetch(today=self.FIRST + timedelta(days=days))
                self.assertEqual(len(urls), requests)
                self.assertEqual(self.spans(urls)[-1][1], self.FIRST + timedelta(days=days))

    def test_scoped_packages_keep_their_scope_in_the_path(self):
        _, urls = self.fetch(package="@hp/tool", today=self.FIRST)
        self.assertEqual(urls, [self.POINT + "2015-01-10:2015-01-10/@hp/tool"])

    def test_names_npm_allows_are_accepted(self):
        for name in ("easegit-cli", "@hp/tool", "a.b_c~d", "-x", "x" * 214):
            with self.subTest(name=name):
                self.assertEqual(self.fetch(package=name, today=self.FIRST)[0].package, name)

    def test_a_malformed_name_is_refused_before_any_request(self):
        for bad in ("", "Easegit", "../etc", "a b", "@scope/", "x?y=1", ".dot", "_under", "easegit-cli\n", "x" * 215):
            with self.subTest(bad=bad), mock.patch.object(npm_data, "get_json") as get:
                with self.assertRaises(FetchError):
                    npm_data.fetch_npm_total(bad, self.TODAY)
                get.assert_not_called()

    def test_unexpected_answers_fail_without_echoing_them(self):
        for answer in ({"downloads": -1}, {"downloads": True}, {"downloads": 1.5},
                       {"downloads": "someone@example.test"}, {"error": "package not found"}, [], None):
            with self.subTest(answer=answer), self.assertRaises(FetchError) as caught:
                self.fetch(lambda url, answer=answer: answer)
            self.assertNotIn("someone@example.test", str(caught.exception))

    def test_a_failure_part_way_gives_no_total_at_all(self):
        def answer(url):
            if "/point/2016-" in url:  # the second window
                raise FetchError("npm is down")
            return {"downloads": 5}

        with self.assertRaises(FetchError):
            self.fetch(answer)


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

    def test_rate_limiting_is_retried(self):
        error = urllib.error.HTTPError("https://example.test", 429, "Too Many Requests", {}, io.BytesIO(b""))
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=[error, self._respond({"ok": 1})]), \
             mock.patch.object(net.time, "sleep"):
            self.assertEqual(net.get_json("https://example.test/x"), {"ok": 1})

    def test_an_oversized_body_is_refused(self):
        with mock.patch.object(net, "MAX_BYTES", 8), \
             mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond({"padding": "x" * 50})):
            with self.assertRaises(FetchError):
                net.get_json("https://example.test/x", retries=0)

    def test_get_sends_no_body_and_returns_json(self):
        with mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond({"ok": 1})) as call:
            self.assertEqual(net.get_json("https://example.test/x"), {"ok": 1})
        request = call.call_args.args[0]
        self.assertEqual((request.get_method(), request.data), ("GET", None))

    def test_a_body_that_is_not_an_object_is_rejected(self):
        with mock.patch.object(net.urllib.request, "urlopen", return_value=self._respond([1, 2])):
            with self.assertRaisesRegex(FetchError, "JSON object"):
                net.post_json("https://example.test", {})


if __name__ == "__main__":
    unittest.main()
