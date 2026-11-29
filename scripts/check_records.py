#!/usr/bin/env python3
"""Read-only HealthOS checks. No network, file writes, or medical inference."""

import argparse
import collections
import datetime as dt
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo


TABLES = ("weight", "workouts", "nutrition", "recovery")
REQUIRED = {"id", "event_date", "reported_on", "recorded_on", "source",
            "status", "supersedes", "notes"}
OUTCOMES = {"completed", "partial", "unknown", "rest"}
TRAINING_TYPES = {"strength", "cardio", "mixed", "rest", "unknown"}
COUNT_SCOPES = {"primary_only", "all_reported", "unknown"}


def active_records(rows):
    """A void correction still supersedes its old version; never resurrect it."""
    replaced = {r["supersedes"] for r in rows if isinstance(r.get("supersedes"), str)}
    return [r for r in rows if isinstance(r.get("id"), str) and r["id"] not in replaced
            and r.get("status") == "active"]


def actual_sessions(rows):
    return [r for r in active_records(rows)
            if r.get("completion") in ("completed", "partial", "unknown")]


def hold_seconds(exercise):
    """Use explicit actual times, never target time or a free-text exception."""
    values = exercise.get("hold_sec_by_set")
    if isinstance(values, list) and values and all(is_number(x) for x in values):
        return sum(values)
    value = exercise.get("total_hold_sec")
    return value if is_number(value) else None


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def row_errors(rows, table, as_of):
    errors = []

    def fail(record, code):
        errors.append({"table": table, "id": record.get("id"), "code": code})

    ids = [r.get("id") for r in rows if isinstance(r.get("id"), str)]
    by_id = {r["id"]: r for r in rows if isinstance(r.get("id"), str)}
    for value, count in collections.Counter(ids).items():
        if count > 1:
            errors.append({"table": table, "id": value, "code": "duplicate_id"})
    children = collections.Counter()
    for r in rows:
        if REQUIRED - r.keys():
            fail(r, "missing_required_fields")
        if not isinstance(r.get("id"), str) or not r.get("id"):
            fail(r, "invalid_id")
        if r.get("status") not in ("active", "void"):
            fail(r, "invalid_status")
        if not isinstance(r.get("source"), str) or not r.get("source"):
            fail(r, "invalid_source")
        dates = {}
        for key in ("event_date", "reported_on", "recorded_on"):
            value = r.get(key)
            if value is None and key == "event_date":
                continue
            try:
                parsed = dt.date.fromisoformat(value)
                if parsed.isoformat() != value or parsed > as_of:
                    raise ValueError
                dates[key] = parsed
            except (ValueError, TypeError):
                fail(r, "invalid_" + key)
        if dates.get("event_date", dt.date.min) > dates.get("reported_on", dt.date.max):
            fail(r, "event_after_report")
        if dates.get("reported_on", dt.date.min) > dates.get("recorded_on", dt.date.max):
            fail(r, "report_after_write")
        target = r.get("supersedes")
        if target is not None:
            if not isinstance(target, str) or target not in by_id:
                fail(r, "orphan_supersedes")
            else:
                children[target] += 1
                parent = by_id[target]
                if r.get("event_date") != parent.get("event_date"):
                    fail(r, "changed_event_date_in_correction")
                if table == "workouts" and r.get("session_id") != parent.get("session_id"):
                    fail(r, "changed_session_in_correction")
                visited, cursor = {r.get("id")}, parent
                while cursor:
                    if cursor.get("id") in visited:
                        fail(r, "supersedes_cycle")
                        break
                    visited.add(cursor.get("id"))
                    previous = cursor.get("supersedes")
                    cursor = by_id.get(previous) if isinstance(previous, str) else None
        for key in ("weight_kg", "duration_min", "strength_duration_min",
                    "cardio_duration_min", "sleep_hours", "steps", "exercise_count"):
            value = r.get(key)
            if value is not None and (not is_number(value) or value < 0):
                fail(r, "invalid_" + key)
        if table == "weight" and r.get("original_unit") == "斤" \
                and is_number(r.get("original_value")) and is_number(r.get("weight_kg")):
            if not math.isclose(r["weight_kg"], r["original_value"] * 0.5):
                fail(r, "weight_unit_conversion")
        if table != "workouts":
            continue
        if r.get("completion") not in tuple(OUTCOMES):
            fail(r, "invalid_completion")
        if r.get("completion") != "rest" and not isinstance(r.get("session_id"), str):
            fail(r, "missing_session_id")
        if r.get("training_type") is not None and r["training_type"] not in tuple(TRAINING_TYPES):
            fail(r, "invalid_training_type")
        if r.get("completion") == "rest" and r.get("training_type") not in (None, "rest"):
            fail(r, "conflicting_rest_type")
        if r.get("exercise_count_scope") is not None and r["exercise_count_scope"] not in tuple(COUNT_SCOPES):
            fail(r, "invalid_count_scope")
        exercises = r.get("exercises")
        if not isinstance(exercises, list) or not all(isinstance(e, dict) for e in exercises):
            fail(r, "invalid_exercises")
            continue
        if r.get("exercise_count_scope") == "all_reported" and r.get("exercise_count") is not None:
            counts = [e.get("count", 1) for e in exercises]
            if all(is_number(v) for v in counts) and sum(counts) != r["exercise_count"]:
                fail(r, "exercise_count_mismatch")
        for e in exercises:
            for key in ("sets", "reps", "weight_kg", "count", "hold_sec",
                        "target_hold_sec", "total_hold_sec"):
                value = e.get(key)
                if value is not None and (not is_number(value) or value < 0):
                    fail(r, "invalid_exercise_" + key)
            if "hold_sec_by_set" not in e:
                continue
            values = e["hold_sec_by_set"]
            if not isinstance(values, list) or not values \
                    or any(v is not None and (not is_number(v) or v < 0) for v in values):
                fail(r, "invalid_hold_sec_by_set")
                continue
            if e.get("sets") is not None and len(values) != e["sets"]:
                fail(r, "hold_set_count_mismatch")
            if all(is_number(v) for v in values) and e.get("total_hold_sec") is not None:
                if not is_number(e["total_hold_sec"]) or not math.isclose(sum(values), e["total_hold_sec"]):
                    fail(r, "hold_total_mismatch")
    for target, count in children.items():
        if count > 1:
            errors.append({"table": table, "id": target, "code": "supersedes_branch"})
    sessions = collections.Counter(r["session_id"] for r in active_records(rows)
                                   if isinstance(r.get("session_id"), str) and r["session_id"])
    for session, count in sessions.items():
        if count > 1:
            errors.append({"table": table, "session": session, "code": "duplicate_active_session"})
    return errors


def source_error(root, source, cache):
    if not isinstance(source, str) or not source:
        return "invalid_source"
    name, _, anchor = source.partition("#")
    path = (root / name).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return "source_outside_project"
    if not path.is_file():
        return "source_missing"
    if anchor:
        if path not in cache:
            cache[path] = path.read_text(encoding="utf-8")
        match = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(anchor) + r"(?![A-Za-z0-9_-])")
        if not any(match.search(line) for line in cache[path].splitlines()
                   if line.startswith("#") or "<a " in line):
            return "source_section_missing"
    return None


def audit(root, as_of):
    tables, errors, cache = {}, [], {}
    for name in TABLES:
        path, rows = root / "data" / (name + ".jsonl"), []
        if not path.is_file():
            errors.append({"file": str(path.relative_to(root)), "code": "file_missing"})
        else:
            for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError
                    rows.append(row)
                except ValueError:
                    errors.append({"table": name, "line": line_no, "code": "invalid_json_object"})
        tables[name] = rows
        errors.extend(row_errors(rows, name, as_of))
        for row in rows:
            for field in ("source", "original_source"):
                if field == "original_source" and field not in row:
                    continue
                code = source_error(root, row.get(field), cache)
                if code:
                    errors.append({"table": name, "id": row.get("id"), "field": field, "code": code})
    all_ids = collections.Counter(r.get("id") for rows in tables.values() for r in rows
                                  if isinstance(r.get("id"), str))
    for value, count in all_ids.items():
        if count > 1:
            errors.append({"id": value, "code": "duplicate_global_id"})
    # Backtick references use project-root paths; source fragments are section IDs.
    markdown = list(root.glob("*.md")) + list((root / "data").glob("*.md")) \
        + list((root / "journal").rglob("*.md")) + list((root / "sources").glob("*.md"))
    local = re.compile(r"(?:[A-Z_]+\.md|(?:data|journal|sources|scripts|tests|backups|inbox|rehab)/[^\s]+\.(?:md|jsonl|py|zip|png|jpg|mp4))(?:#[A-Za-z0-9_-]+)?$")
    for path in markdown:
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for value in re.findall(r"`([^`\n]+)`", line):
                if "YYYY" in value or any(c in value for c in "*<>") or not local.fullmatch(value):
                    continue
                code = source_error(root, value, cache)
                if code:
                    errors.append({"file": str(path.relative_to(root)), "line": line_no, "code": code, "reference": value})
    active = {k: active_records(v) for k, v in tables.items()}
    state_path = root / "CURRENT_STATE.md"
    state = state_path.read_text(encoding="utf-8") if state_path.is_file() else ""
    def dated(row):
        return isinstance(row.get("event_date"), str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["event_date"]))

    selections = {
        "最新训练": [r for r in actual_sessions(tables["workouts"]) if dated(r)],
        "最新称重": [r for r in active["weight"] if r.get("kind") == "measurement" and dated(r)],
        "最新摄入": [r for r in active["nutrition"] if r.get("record_type") != "daily_summary" and dated(r)],
    }
    for label, candidates in selections.items():
        refs = re.findall(re.escape(label) + r"：`([^`]+)`", state)
        if not candidates:
            if refs:
                errors.append({"file": "CURRENT_STATE.md", "code": "stale_latest_pointer", "label": label, "expected": None})
            continue
        latest = max(enumerate(candidates), key=lambda item: (
            item[1]["event_date"], item[1].get("reported_on") if isinstance(item[1].get("reported_on"), str) else "", item[0]))[1]
        if refs != [latest["id"]]:
            errors.append({"file": "CURRENT_STATE.md", "code": "stale_latest_pointer", "label": label, "expected": latest["id"]})
    sessions = actual_sessions(tables["workouts"])
    return {
        "as_of": as_of.isoformat(),
        "tables": {name: {"rows": len(rows), "active": len(active[name])} for name, rows in tables.items()},
        "actual_sessions": len(sessions),
        "session_outcomes": dict(collections.Counter(r["completion"] for r in active["workouts"]
                                                    if isinstance(r.get("completion"), str))),
        "legacy_sessions_without_training_type": sum(not r.get("training_type") for r in sessions),
        "dated_weight_days": len({r["event_date"] for r in selections["最新称重"]}),
        "journal_days": len(list((root / "journal").glob("????-??/????-??-??.md"))),
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=dt.date.fromisoformat,
                        default=dt.datetime.now(ZoneInfo("Asia/Shanghai")).date())
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="directory containing the health records")
    args = parser.parse_args()
    result = audit(args.root.resolve(), args.as_of)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
