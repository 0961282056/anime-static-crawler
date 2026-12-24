"""Summarize saved GitHub Actions REST responses without network access."""

import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TAIPEI = timezone(timedelta(hours=8))
# Local hour, minute and optional weekday (Monday = 0).
SLOTS = {
    "crawler": (1, 0, None),
    "selector-canary": (9, 15, None),
    "source-audit": (10, 30, 0),
    "review-reminders": (11, 0, None),
}
STEPS = {
    "gate": "Run pre-crawl quality gate",
    "crawl_build": "Crawl, validate, and build",
    "publish": "Publish validated data pull request",
}


def local(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Expected timezone-aware REST timestamps")
    return stamp.astimezone(TAIPEI)


def previous_slot(name, created):
    hour, minute, weekday = SLOTS[name]
    slot = created.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot > created:
        slot -= timedelta(days=1)
    if weekday is not None:
        slot -= timedelta(days=(slot.weekday() - weekday) % 7)
    return slot


def seconds(start, end):
    return int((end - start).total_seconds())


def stage(item):
    if item is None:
        return ""
    result = outcome(item)
    if result != "skipped" and item.get("started_at") and item.get("completed_at"):
        return f"{result}/{seconds(local(item['started_at']), local(item['completed_at']))}"
    return result


def outcome(item):
    if item.get("conclusion"):
        return item["conclusion"]
    return (
        "pending"
        if item.get("status") in {"queued", "in_progress", "waiting", "pending"}
        else "unknown"
    )


def records(path, key):
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get(key) or []


def jobs_for(directory, run_id, attempt):
    path = directory / f"{run_id}-{attempt}.json"
    if not path.exists():
        path = directory / f"{run_id}.json"
    return [
        j
        for j in records(path, "jobs")
        if j.get("run_id") == run_id and j.get("run_attempt") == attempt
    ]


def steps_for(jobs):
    steps = {
        s.get("name"): s
        for j in jobs
        if j.get("conclusion") != "skipped"
        for s in (j.get("steps") or [])
    }
    if any(
        j.get("name") == "publish-data-pr" and j.get("conclusion") == "skipped"
        for j in jobs
    ):
        steps[STEPS["publish"]] = {"conclusion": "skipped"}
    return steps


def rows(directory):
    seen = set()
    for file in sorted(directory.glob("runs*.json")):
        for run in records(file, "workflow_runs"):
            name = Path(run.get("path") or "").stem
            if (
                run.get("head_branch") != "main"
                or run.get("event") != "schedule"
                or name not in SLOTS
                or not all(
                    run.get(k)
                    for k in ("id", "run_number", "run_attempt", "created_at")
                )
            ):
                continue
            key = (int(run["id"]), int(run["run_attempt"]))
            if key in seen:
                continue
            seen.add(key)
            created = local(run["created_at"])
            slot = previous_slot(name, created)
            jobs = jobs_for(directory, *key)
            first = min(
                (
                    local(j["started_at"])
                    for j in jobs
                    if j.get("started_at") and j.get("conclusion") != "skipped"
                ),
                default=None,
            )
            steps = steps_for(jobs)
            yield [
                name,
                int(run["run_number"]),
                *key,
                slot.date(),
                created.isoformat(),
                seconds(slot, created),
                local(run["run_started_at"]).isoformat()
                if run.get("run_started_at")
                else "",
                seconds(created, first) if first and key[1] == 1 else "",
                outcome(run),
                *(
                    stage(steps.get(STEPS[k]))
                    for k in ("gate", "crawl_build", "publish")
                ),
            ]


def main(directory):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "workflow",
            "number",
            "id",
            "attempt",
            "previous_slot_date",
            "created_tw",
            "offset_s",
            "run_started_tw",
            "first_job_after_creation_s",
            "result",
            "gate",
            "crawl_build",
            "publish",
        ]
    )
    writer.writerows(rows(directory))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
