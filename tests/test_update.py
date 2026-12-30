"""Runs the whole engine with stand-in news and Claude replies. No key or internet needed."""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import update  # noqa: E402

A, B = "https://alpha.example/news/probe/", "https://www.beta.example/probe"
NOW = datetime(2027, 1, 4, 11, 17, tzinfo=timezone.utc)
GOOD = ["The Lark probe entered orbit around Venus on Sunday.", "It will map the planet’s clouds & winds for two years.",
        "The first images are expected in March."]
PAGE = "Lark arrived at Venus on Sunday after a long cruise and the team cheered as the signal came back to Earth."


def page(url, text=PAGE):
    return NS(type="web_fetch_tool_result", tool_use_id=url, content=NS(type="web_fetch_result", url=url,
              content=NS(source=NS(type="text", data=text))))


def reply(data, pages=(A, B), stop="end_turn", text=PAGE):
    blocks = [NS(type="text", text="Looking into it.")] + [page(u, text) for u in pages]
    if data is not None:
        blocks.append(NS(type="text", text=json.dumps(data)))
    return NS(content=blocks, stop_reason=stop, usage=NS(input_tokens=1000, output_tokens=100,
              server_tool_use=NS(web_search_requests=1)))


def draft(sentences=GOOD, urls=(A, B)):
    return {"topic": "Lark", "sentences": list(sentences), "sources": [{"name": "Site & Co", "url": u} for u in urls]}


def verdict(ok=True, by=(A, B), outdated=False, count=3):
    return {"sentences": [{"number": i + 1, "supported": ok, "confirmed_by": list(by), "problem": "" if ok else "Wrong date."}
                          for i in range(count)], "outdated": outdated, "outdated_reason": "Newer event." if outdated else ""}


class Fake:
    def __init__(self, *replies):
        self.replies, self.calls, self.messages = list(replies), [], self

    def create(self, **kw):
        self.calls.append(json.loads(json.dumps(kw, default=str)))
        return self.replies.pop(0)


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        shutil.copytree(ROOT / "site", self.root / "site")
        shutil.copy(ROOT / "settings.json", self.root)
        self.configure(stories_per_day=1)
        self.addCleanup(setattr, update, "SPARE", update.SPARE)
        update.SPARE = 0
        (self.root / "stories").mkdir()
        self.before = self.html()

    def configure(self, **changes):
        path = self.root / "settings.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))

    def sent(self, call, message=0):
        return self.fake.calls[call]["messages"][message]["content"][0]["text"]

    def html(self):
        return (self.root / "site/index.html").read_text("utf-8")

    def go(self, *replies, **kw):
        self.fake = Fake(*replies)
        news = [{"title": "Lark arrives", "url": A, "news_site": "Alpha", "published_at": "2027-01-03", "summary": None}]
        return update.run(self.fake, self.root, NOW, kw.pop("headlines", lambda *_: news), **kw)

    def refused(self, *replies, says=""):
        with self.assertRaises(update.Stop):
            self.go(*replies)
        self.assertEqual(self.before, self.html())
        self.assertEqual([], list((self.root / "stories").iterdir()))
        if says:
            self.assertIn(says, self.sent(-1, -1))

    def test_good_story_is_saved(self):
        summary = self.go(reply(draft()), reply(verdict()))
        page_now = self.html()
        self.assertIn("clouds &amp; winds", page_now)
        self.assertIn("<!--date-->January 4, 2027<!--/date-->", page_now)
        self.assertIn(f'<a href="{A}">Site &amp; Co</a>', page_now)
        self.assertEqual(GOOD, json.loads((self.root / "stories/2027-01-04.json").read_text("utf-8"))["stories"][0]["sentences"])
        self.assertIn("passed the fact check", summary)

    def test_a_second_run_replaces_the_first(self):
        self.go(reply(draft()), reply(verdict()))
        other = ["A rocket launched on Monday."] + GOOD[1:]
        self.go(reply(draft(other)), reply(verdict()))
        self.assertIn("A rocket launched", self.html())
        self.assertNotIn("Lark probe entered", self.html())

    def test_dry_run_saves_nothing(self):
        self.go(reply(draft()), reply(verdict()), dry_run=True)
        self.assertEqual(self.before, self.html())

    def test_rejected_draft_gets_one_rewrite(self):
        self.go(reply(draft(GOOD[:2])), reply(draft()), reply(verdict()))
        self.assertIn("Write 3 to 5", self.sent(1, -1))

    def test_copied_wording(self):
        copied = ["Lark arrived at Venus on Sunday after a long cruise."] + GOOD[1:]
        self.refused(reply(draft(copied)), reply(draft(copied)), says="Reword this")

    def test_invented_source(self):
        bad = draft(urls=(A, "https://made-up.example/x"))
        self.refused(reply(bad), reply(bad), says="never opened")

    def test_one_source_is_not_enough(self):
        self.refused(reply(draft(urls=(A,))), reply(draft(urls=(A, A))), says="two sources")

    def test_relative_days_and_length(self):
        self.refused(reply(draft(["It landed today."] + GOOD[1:])),
                     reply(draft(["Word " * 90 + "."] + GOOD[1:])), says="weekday")

    def test_failed_fact_check(self):
        self.refused(reply(draft()), reply(verdict(False)), reply(draft()), reply(verdict(False)))
        self.assertIn("Wrong date", self.sent(2, -1))

    def test_main_event_needs_two_sites(self):
        self.refused(reply(draft()), reply(verdict(by=(A,))), reply(draft()), reply(verdict(by=(A,))))

    def test_checker_must_cover_every_sentence(self):
        self.refused(reply(draft()), reply(verdict(count=2)), reply(draft()), reply(verdict(count=2)))

    def test_checker_gets_source_text_and_no_web_tools(self):
        self.go(reply(draft()), reply(verdict()))
        self.assertIn(PAGE, self.sent(1))
        self.assertIn("Lark arrives", self.sent(1))
        self.assertNotIn("tools", self.fake.calls[1])

    def test_unreadable_source_is_refused(self):
        self.refused(reply(draft(), text=""), reply(draft(), text=""), says="no readable text")

    def test_rewrite_continues_both_conversations(self):
        self.go(reply(draft()), reply(verdict(False)), reply(draft(), pages=()), reply(verdict()))
        self.assertEqual(3, len(self.fake.calls[2]["messages"]))
        self.assertEqual(3, len(self.fake.calls[3]["messages"]))
        self.assertNotIn(PAGE, self.sent(3, -1))        # already shown, so not paid for twice
        self.assertEqual({"type": "ephemeral"}, self.fake.calls[0]["messages"][0]["content"][0]["cache_control"])

    def other(self, topic="Moon"):
        """A second story, from its own pair of reports."""
        urls = (A + topic, B + "/" + topic)
        return [reply({**draft(urls=urls), "topic": topic}, pages=urls), reply(verdict(by=urls))]

    def test_several_stories(self):
        self.configure(stories_per_day=2)
        summary = self.go(reply(draft()), reply(verdict()), *self.other("Moon & Mars"))
        self.assertIn("Lark", self.sent(2).split("Already handled")[1])
        self.assertIn("<h2>Moon &amp; Mars</h2>", self.html())
        self.assertIn("2 of 2 stories", summary)
        self.go(reply(draft()), reply(verdict()), reply(draft([], ())))
        self.assertNotIn("<h2>", self.html())           # yesterday's extras do not linger

    def test_failed_story_is_left_out_and_replaced(self):
        self.configure(stories_per_day=2)
        update.SPARE = 1
        bad = [reply(draft()), reply(verdict(False))] * 2
        self.assertIn("2 of 2", self.go(*bad, *self.other("Moon"), *self.other("Mars")))
        self.assertIn("Lark (could not be confirmed)", self.sent(4))

    def test_giving_up_on_a_rewrite_does_not_end_the_run(self):
        update.SPARE = 1
        self.assertIn("1 of 1", self.go(reply(draft()), reply(verdict(False)), reply(draft([], ())), *self.other()))

    def test_same_report_cannot_be_used_twice(self):
        self.configure(stories_per_day=2)
        self.assertIn("1 of 2", self.go(reply(draft()), reply(verdict()), reply(draft()), reply(draft())))
        self.assertIn("already uses this report", self.sent(3, -1))

    def test_cost_limit_stops_new_stories(self):
        self.configure(stories_per_day=5, max_cost_per_run=0.01)
        self.assertIn("1 of 5", self.go(reply(draft()), reply(verdict())))

    def test_cost_counts_cached_tokens(self):
        budget = update.Budget(1)
        budget.add("checker", "claude-sonnet-5-6", NS(input_tokens=1_000_000, output_tokens=100_000,
                   cache_read_input_tokens=1_000_000, cache_creation_input_tokens=1_000_000))
        self.assertAlmostEqual(2 + 1 + 0.10 + 2.50, budget.cost)

    def test_outdated(self):
        self.refused(reply(draft()), reply(verdict(outdated=True)), reply(draft()), reply(verdict(outdated=True)))

    def test_paused_turn_continues_and_keeps_pages(self):
        self.go(reply(None, stop="pause_turn"), reply(draft(), pages=()), reply(verdict()))
        self.assertEqual(2, len(self.fake.calls[1]["messages"]))

    def test_redirected_source_counts(self):
        first = reply(draft(), pages=(A,))
        moved = page("https://beta.example/moved")
        moved.tool_use_id = "t1"
        first.content[1:1] = [NS(type="server_tool_use", name="web_fetch", id="t1", input={"url": B}), moved]
        self.go(first, reply(verdict()))
        self.assertIn(B, self.html())

    def test_unreadable_or_cut_off_reply(self):
        self.refused(reply(None))
        self.refused(reply(draft(), stop="max_tokens"))

    def test_works_without_the_headline_service(self):
        self.go(reply(draft()), reply(verdict()), headlines=lambda *_: [])
        self.assertIn("Use web search", self.sent(0))

    def test_recent_stories_are_passed_on(self):
        for day in ("2027-01-02", "2026-12-01"):
            (self.root / f"stories/{day}.json").write_text(json.dumps({"sentences": [f"Old {day}."]}))
        self.go(reply(draft()), reply(verdict()))
        sent = self.sent(0)
        self.assertIn("Old 2027-01-02", sent)
        self.assertNotIn("Old 2026-12-01", sent)

    def test_blocked_sites(self):
        self.configure(blocked_sites=["beta.example"])
        self.refused(reply(draft()), reply(draft()), says="cannot be used")
        self.assertEqual(["beta.example"], self.fake.calls[0]["tools"][0]["blocked_domains"])

    def test_missing_marker_stops(self):
        path = self.root / "site/index.html"
        path.write_text(self.before.replace("<!--date-->", ""), "utf-8")
        self.before = self.html()
        self.refused(reply(draft()), reply(verdict()))


if __name__ == "__main__":
    unittest.main()
