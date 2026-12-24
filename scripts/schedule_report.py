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
    result = item["conclusion"] or "pending"
    if result != "skipped" and item.get("started_at") and item.get("completed_at"):
        return f"{result}/{seconds(local(item['started_at']), local(item['completed_at']))}"
    return result


def rows(directory):
    seen = set()
    for file in sorted(directory.glob("runs*.json")):
        for run in json.loads(file.read_text(encoding="utf-8"))["workflow_runs"]:
            name = Path(run["path"]).stem
            if (
                run["head_branch"] != "main"
                or run["event"] != "schedule"
                or name not in SLOTS
            ):
                continue
            key = (int(run["id"]), int(run["run_attempt"]))
            if key in seen:
                continue
            seen.add(key)
            created = local(run["created_at"])
            slot = previous_slot(name, created)
            jobs_file = directory / f"{key[0]}.json"
            jobs = []
            if jobs_file.exists():
                jobs = [
                    job
                    for job in json.loads(jobs_file.read_text(encoding="utf-8"))["jobs"]
                    if (job["run_id"], job["run_attempt"]) == key
                ]
            first = min(
                (
                    local(j["started_at"])
                    for j in jobs
                    if j.get("started_at") and j["conclusion"] != "skipped"
                ),
                default=None,
            )
            steps = {s["name"]: s for j in jobs for s in j["steps"]}
            if any(
                j["name"] == "publish-data-pr" and j["conclusion"] == "skipped"
                for j in jobs
            ):
                steps.setdefault(STEPS["publish"], {"conclusion": "skipped"})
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
                run["conclusion"] or "pending",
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
