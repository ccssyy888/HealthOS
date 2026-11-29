#!/usr/bin/env python3
"""Read-only training summary for the HealthOS desktop calendar (stdlib only)."""

import argparse
import datetime as dt
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from check_records import active_records, row_errors


ROOT = Path(__file__).resolve().parents[1]
SHANGHAI = ZoneInfo("Asia/Shanghai")
ACTUAL = {"completed", "partial", "unknown"}
GROUPS = {
    "chest": ("胸部", "胸", r"胸部|练胸|胸背|胸肩", r"卧推|推胸|夹胸"),
    "back": ("背部", "背", r"背部|练背|胸背", r"悍马划船|器械划船|坐姿划船|高位下拉|引体向上"),
    "legs": ("腿部", "腿", r"腿部|练腿|下肢力量", r"深蹲|倒蹬|腿举|髋内收|腿屈伸|腿弯举"),
    "shoulders": ("肩部", "肩", r"肩部|练肩|胸肩", r"侧平举|肩推|推肩"),
    "arms": ("手臂", "臂", r"手臂|练臂|二头|三头", r"(?<!腿)弯举|三头下压"),
    "core": ("核心", "腹", r"核心|腹部|练腹", r"平板支撑|卷腹|死虫"),
    "glutes": ("臀部", "臀", r"臀部|练臀", r"臀推|臀桥"),
}
NECK = r"肩颈|颈部|颈后|颈桥|枕下|肩胛|前锯肌"
CARDIO = r"有氧|爬坡|跑步|划船器|骑行|快走"
NEGATIVE = re.compile(r"未做|未练|没练|没做|没有练|没有做|不练|不做|取消|准备|计划|建议|下次")


class RecordReadError(ValueError):
    pass


def positive_text(value):
    """Only explicit activity/exercise labels, never feedback or coaching notes."""
    if not isinstance(value, str):
        return ""
    return "；".join(part for part in re.split(r"[，,；;。()（）]", value)
                    if not NEGATIVE.search(part))


def classify(record):
    activity = positive_text(record.get("activity"))
    exercises = record.get("exercises") or []
    declared = "；".join([activity] + [positive_text(e.get("muscle_group")) for e in exercises])
    names = "；".join(positive_text(e.get("name")) for e in exercises)
    groups = {key for key, (_, _, declared_pattern, move_pattern) in GROUPS.items()
              if re.search(declared_pattern, declared) or re.search(move_pattern, names)}
    cardio = (record.get("training_type") in {"cardio", "mixed"}
              or bool(re.search(CARDIO, activity))
              or bool(record.get("cardio")))
    neck = bool(re.search(NECK, declared + "；" + names))
    return groups, cardio, neck


def training_labels(classifications):
    groups = set().union(*(tags[0] for tags in classifications))
    labels = [GROUPS[key][1] for key in GROUPS if key in groups]
    if any(tags[2] for tags in classifications):
        labels.append("肩颈")
    if any(tags[1] for tags in classifications):
        labels.append("有氧")
    return labels or (["训练"] if classifications else [])


def read_records(path, as_of):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise RecordReadError("无法读取训练文件") from exc
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RecordReadError(f"训练文件第 {number} 行暂时无法解析") from exc
        if not isinstance(row, dict):
            raise RecordReadError(f"训练文件第 {number} 行不是记录对象")
        rows.append(row)
    try:
        errors = row_errors(rows, "workouts", as_of)
    except (TypeError, ValueError, KeyError) as exc:
        raise RecordReadError("训练记录字段异常") from exc
    if errors:
        raise RecordReadError("训练记录待核对：" + errors[0]["code"])
    return rows


def summarize(rows, as_of):
    first = as_of - dt.timedelta(days=6)
    records = active_records(rows)
    # A session is not inferred from a date; distinct same-day sessions remain distinct.
    actual = [r for r in records if r.get("completion") in ACTUAL]
    seen_sessions = set()
    sessions = []
    for record in actual:
        key = record.get("session_id") or record["id"]
        if key not in seen_sessions:
            seen_sessions.add(key)
            sessions.append(record)
    dated = [(dt.date.fromisoformat(r["event_date"]), r) for r in sessions if r.get("event_date")]
    dated = [(day, record) for day, record in dated if day <= as_of]
    classified = [(day, record, classify(record)) for day, record in dated]
    recent = [(day, record, tags) for day, record, tags in classified if day >= first]
    rests = {r["event_date"] for r in records if r.get("completion") == "rest" and r.get("event_date")}

    calendar = []
    for offset in range(7):
        day = first + dt.timedelta(days=offset)
        on_day = [(record, tags) for date, record, tags in recent if date == day]
        labels = training_labels([tags for _, tags in on_day])
        if on_day:
            state = "trained"
        elif day.isoformat() in rests:
            state, labels = "rest", ["休息"]
        else:
            state, labels = "unreported", ["未报"]
        calendar.append({"date": day.isoformat(), "label": day.strftime("%m/%d"),
                         "weekday": "一二三四五六日"[day.weekday()], "today": day == as_of,
                         "state": state, "labels": labels, "sessions": len(on_day)})

    groups = []
    for key, (label, _, _, _) in GROUPS.items():
        dates = [day for day, _, tags in recent if key in tags[0]]
        if dates:
            last = max(dates)
            groups.append({"key": key, "label": label, "last_date": last.isoformat(),
                           "days_ago": (as_of - last).days})
    groups.sort(key=lambda group: (-dt.date.fromisoformat(group["last_date"]).toordinal(), group["key"]))
    neck_dates = [day for day, _, tags in classified if tags[2]]
    neck = None
    if neck_dates:
        last = max(neck_dates)
        neck = {"last_date": last.isoformat(), "days_ago": (as_of - last).days,
                "outside_window": last < first}
    last_training = max((day for day, _ in dated), default=None)
    last_labels = training_labels([tags for day, _, tags in classified if day == last_training])
    return {"schema_version": 1, "ok": True, "as_of": as_of.isoformat(),
            "window_start": first.isoformat(), "session_count": len(recent),
            "calendar": calendar, "groups": groups, "shoulder_neck": neck,
            "latest_training_date": last_training.isoformat() if last_training else None,
            "latest_training_days_ago": (as_of - last_training).days if last_training else None,
            "latest_training_labels": last_labels,
            "undated_sessions": sum(not r.get("event_date") for r in sessions)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=dt.date.fromisoformat)
    parser.add_argument("--workouts", type=Path, default=ROOT / "data/workouts.jsonl")
    args = parser.parse_args()
    now = dt.datetime.now(SHANGHAI)
    as_of = args.as_of or now.date()
    try:
        result = summarize(read_records(args.workouts, as_of), as_of)
    except RecordReadError as exc:
        result = {"schema_version": 1, "ok": False, "error": str(exc)}
    result["read_at"] = now.isoformat(timespec="seconds")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
