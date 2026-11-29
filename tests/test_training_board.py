"""Training-calendar regressions using synthetic records, not changing real data."""

import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import training_board as board


AS_OF = dt.date(2026, 11, 5)


def row(record_id, day="2026-11-03", **extra):
    result = {"id": record_id, "event_date": day, "reported_on": "2026-11-05",
              "recorded_on": "2026-11-05", "status": "active", "supersedes": None,
              "session_id": record_id, "completion": "completed", "exercises": [],
              "activity": "背部力量训练", "source": "journal/fixture.md#event", "notes": "fixture"}
    result.update(extra)
    return result


class TrainingBoardTests(unittest.TestCase):
    def test_recency_uses_latest_valid_training_even_outside_calendar(self):
        for days in [0, 1, 2, 30]:
            with self.subTest(days=days):
                day = (AS_OF - dt.timedelta(days=days)).isoformat()
                rows = [row("a", day=day, activity="胸部力量训练与爬坡有氧"),
                        row("rest", day=AS_OF.isoformat(), completion="rest", session_id=None),
                        row("void", day=AS_OF.isoformat(), status="void")]
                summary = board.summarize(rows, AS_OF)
                self.assertEqual(summary["latest_training_date"], day)
                self.assertEqual(summary["latest_training_days_ago"], days)
                self.assertEqual(summary["latest_training_labels"], ["胸", "有氧"])
                if days == 30:
                    self.assertEqual(summary["session_count"], 0)
        summary = board.summarize([row("undated", day=None)], AS_OF)
        self.assertIsNone(summary["latest_training_days_ago"])
        self.assertEqual(summary["latest_training_labels"], [])

    def test_revisions_and_void_chains_never_add_sessions(self):
        rows = [row("a", session_id="s1"), row("b", session_id="s1", supersedes="a"),
                row("c", session_id="s2"), row("d", session_id="s2", supersedes="c", status="void")]
        summary = board.summarize(rows, AS_OF)
        self.assertEqual(summary["session_count"], 1)
        self.assertEqual(summary["calendar"][4]["sessions"], 1)

    def test_mixed_unknown_partial_and_distinct_same_day_sessions(self):
        rows = [row("a", completion="unknown", activity="胸部力量训练与爬坡有氧", training_type="mixed"),
                row("b", completion="partial", activity="腿部力量训练"),
                row("c", day="2026-11-02", completion="rest", session_id=None, activity="当日未训练")]
        summary = board.summarize(rows, AS_OF)
        self.assertEqual(summary["session_count"], 2)
        day = summary["calendar"][4]
        self.assertEqual(day["sessions"], 2)
        self.assertEqual(set(day["labels"]), {"胸", "腿", "有氧"})
        self.assertEqual(summary["calendar"][3]["state"], "rest")
        self.assertEqual(summary["calendar"][5]["state"], "unreported")

    def test_neck_is_separate_and_old_training_stays_out_of_window(self):
        rows = [row("old", day="2026-10-28", activity="背部力量训练与肩颈针对性训练"),
                row("new", activity="背部力量训练")]
        summary = board.summarize(rows, AS_OF)
        self.assertEqual(summary["session_count"], 1)
        self.assertEqual([g["key"] for g in summary["groups"]], ["back"])
        self.assertEqual(summary["shoulder_neck"], {"last_date": "2026-10-28", "days_ago": 8,
                                                    "outside_window": True})

    def test_no_synergist_or_coaching_inference_and_leg_curls_are_not_arms(self):
        record = row("a", activity="腿部力量训练", exercises=[{"name": "坐姿腿弯举"}],
                     feedback="建议下次练胸，肩颈不适", notes="下次练背")
        self.assertEqual(board.classify(record), ({"legs"}, False, False))
        groups, cardio, _ = board.classify(row("b", activity="未练背；只做爬坡有氧"))
        self.assertEqual(groups, set())
        self.assertTrue(cardio)
        self.assertEqual(board.classify(row("c", activity="背部力量训练"))[0], {"back"})

    def test_cross_year_window_and_undated_sessions(self):
        summary = board.summarize([row("undated", day=None)], dt.date(2027, 1, 2))
        self.assertEqual(summary["window_start"], "2026-12-27")
        self.assertEqual(summary["calendar"][-1]["date"], "2027-01-02")
        self.assertEqual(summary["session_count"], 0)
        self.assertEqual(summary["undated_sessions"], 1)

    def test_read_is_immutable_and_incomplete_json_is_an_error(self):
        with tempfile.TemporaryDirectory(prefix="healthos-board-") as directory:
            path = Path(directory) / "workouts.jsonl"
            path.write_text(json.dumps(row("a")) + "\n", encoding="utf-8")
            digest = hashlib.sha256(path.read_bytes()).digest()
            records = board.read_records(path, AS_OF)
            self.assertEqual(board.summarize(records, AS_OF)["session_count"], 1)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)
            with path.open("a") as output:
                output.write('{"id":')
            with self.assertRaisesRegex(board.RecordReadError, "第 2 行"):
                board.read_records(path, AS_OF)
            path.write_text(json.dumps(row("a")) + "\n" + json.dumps(row("b", session_id="a")))
            with self.assertRaisesRegex(board.RecordReadError, "duplicate_active_session"):
                board.read_records(path, AS_OF)


if __name__ == "__main__":
    unittest.main()
