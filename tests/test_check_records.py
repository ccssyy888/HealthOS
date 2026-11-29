"""Regression cases for actual HealthOS counting and provenance pitfalls."""

import copy
import datetime as dt
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("healthos_check", ROOT / "scripts/check_records.py")
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)
AS_OF = dt.date(2026, 10, 28)


def row(record_id="w1", **changes):
    value = {"id": record_id, "event_date": "2026-10-17", "reported_on": "2026-10-18",
             "recorded_on": "2026-10-28", "source": "journal/day.md#event-01",
             "status": "active", "supersedes": None, "notes": "fixture",
             "session_id": "s1", "completion": "completed", "exercises": []}
    value.update(changes)
    return value


class RecordChecks(unittest.TestCase):
    def test_void_correction_does_not_resurrect_previous_version(self):
        rows = [row("w1"), row("w2", supersedes="w1"),
                row("w3", supersedes="w2", status="void")]
        self.assertEqual(check.active_records(rows), [])

    def test_unknown_and_stopped_sessions_count_but_rest_does_not(self):
        rows = [row("a", completion="partial"), row("b", completion="unknown", session_id="s2"),
                row("c", completion="rest", session_id=None)]
        self.assertEqual(len(check.actual_sessions(rows)), 2)
        self.assertEqual(check.row_errors(rows, "workouts", AS_OF), [])

    def test_correction_chain_orphan_cycle_branch_and_duplicate_session(self):
        examples = [
            ([row("a", supersedes="missing")], "orphan_supersedes"),
            ([row("a", supersedes="b"), row("b", supersedes="a")], "supersedes_cycle"),
            ([row("a"), row("b", supersedes="a"), row("c", supersedes="a")], "supersedes_branch"),
            ([row("a"), row("b")], "duplicate_active_session"),
        ]
        for rows, expected in examples:
            with self.subTest(expected=expected):
                self.assertIn(expected, {e["code"] for e in check.row_errors(rows, "workouts", AS_OF)})

    def test_unequal_holds_are_105_seconds_not_target_times_four(self):
        exercise = {"sets": 4, "target_hold_sec": 30, "hold_sec_by_set": [30, 30, 30, 15],
                    "total_hold_sec": 105}
        self.assertEqual(check.hold_seconds(exercise), 105)
        record = row(exercises=[exercise])
        self.assertEqual(check.row_errors([record], "workouts", AS_OF), [])
        record = copy.deepcopy(record)
        record["exercises"][0]["total_hold_sec"] = 120
        self.assertIn("hold_total_mismatch", {e["code"] for e in check.row_errors([record], "workouts", AS_OF)})
        self.assertIsNone(check.hold_seconds({"sets": 4, "hold_sec": 30, "set_detail": "last set 15"}))
        self.assertIsNone(check.hold_seconds({"hold_sec_by_set": [30, None]}))

    def test_count_scope_allows_grouped_moves_and_incomplete_legacy_names(self):
        record = row(exercise_count=5, exercise_count_scope="all_reported",
                     exercises=[{"count": 3}, {"count": 1}, {"count": 1}])
        self.assertEqual(check.row_errors([record], "workouts", AS_OF), [])
        record["exercise_count"] = 4
        self.assertIn("exercise_count_mismatch", {e["code"] for e in check.row_errors([record], "workouts", AS_OF)})
        record.pop("exercise_count_scope")
        self.assertEqual(check.row_errors([record], "workouts", AS_OF), [])

    def test_source_anchor_is_exact_and_stays_inside_project(self):
        # The fixture contains synthetic text only and is cleaned up by stdlib.
        with tempfile.TemporaryDirectory(prefix="healthos-check-") as name:
            root = Path(name)
            (root / "day.md").write_text("## event-010 · another event\n")
            self.assertEqual(check.source_error(root, "day.md#event-01", {}), "source_section_missing")
            (root / "day.md").write_text("## event-01 · report\n")
            self.assertIsNone(check.source_error(root, "day.md#event-01", {}))
            self.assertEqual(check.source_error(root, "../outside.md", {}), "source_outside_project")

    def test_bad_field_types_return_errors_instead_of_crashing(self):
        invalid = row(id=[], status=[], completion=[], supersedes=[], session_id=[])
        codes = {e["code"] for e in check.row_errors([invalid], "workouts", AS_OF)}
        self.assertTrue({"invalid_id", "invalid_status", "invalid_completion", "orphan_supersedes"} <= codes)
        self.assertEqual(check.active_records([invalid]), [])

    def test_latest_pointers_ignore_baseline_and_daily_summary(self):
        # Synthetic fixture: never pin tests to a changing personal record count.
        with tempfile.TemporaryDirectory(prefix="healthos-check-") as name:
            root = Path(name)
            (root / "data").mkdir()
            (root / "report.md").write_text("## event-01 · source\n")
            def common(record_id, event_date="2026-10-17", **extra):
                result = row(record_id, event_date=event_date, source="report.md#event-01", **extra)
                result.pop("session_id")
                result.pop("completion")
                result.pop("exercises")
                return result
            values = {
                "workouts": [row("exercise-1", source="report.md#event-01", completion="unknown")],
                "weight": [common("baseline-1", None, kind="baseline_report"),
                           common("measure-1", kind="measurement")],
                "nutrition": [common("meal-1"), common("summary-1", "2026-10-18", record_type="daily_summary")],
                "recovery": [],
            }
            for table, rows in values.items():
                (root / "data" / (table + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))
            state = "最新训练：`exercise-1`\n最新称重：`measure-1`\n最新摄入：`meal-1`\n"
            (root / "CURRENT_STATE.md").write_text(state)
            result = check.audit(root, AS_OF)
            self.assertEqual(result["errors"], [])
            self.assertEqual(result["actual_sessions"], 1)
            self.assertEqual(result["dated_weight_days"], 1)
            (root / "CURRENT_STATE.md").write_text(state.replace("exercise-1", "stale-id"))
            self.assertIn("stale_latest_pointer", {e["code"] for e in check.audit(root, AS_OF)["errors"]})


if __name__ == "__main__":
    unittest.main()
