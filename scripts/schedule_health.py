"""Read a saved Actions snapshot. Never poll or trigger workflows."""

import argparse
import csv
import json
from datetime import timedelta
from pathlib import Path

from scripts.schedule_report import STEPS, jobs_for, local, records, steps_for

CANONICAL = "Wait for canonical deployment and compare every data file and asset"
BROWSER = "Verify actual production cards and source links"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def completed(step, start, as_of):
    if step.get("conclusion") == "success" and step.get("completed_at"):
        end = local(step["completed_at"])
        if start <= end <= as_of:
            return end
    return None


def verification(directory, release, run, as_of):
    # The release CSV is the reviewed PR-to-merge mapping. The push must
    # independently identify the same revision and verification attempt.
    if not (
        release.get("quality") == "success"
        and all(
            (release.get(k) or "").split("/")[0] == "success"
            for k in ("canonical", "browser")
        )
        and release.get("merge_sha")
        and release.get("merged_tw")
        and run.get("head_sha") == release["merge_sha"]
        and run.get("head_branch") == "main"
        and run.get("event") == "push"
        and run.get("path") == ".github/workflows/verify-production.yml"
        and run.get("created_at")
        and run.get("run_attempt")
    ):
        return None
    start = local(run["created_at"])
    if start < local(release["merged_tw"]):
        return None
    jobs = jobs_for(directory, run["id"], run["run_attempt"])
    steps = steps_for(
        [
            j
            for j in jobs
            if j.get("name") == "verify" and j.get("conclusion") == "success"
        ]
    )
    canonical = completed(steps.get(CANONICAL, {}), start, as_of)
    if canonical:
        return completed(steps.get(BROWSER, {}), canonical, as_of)
    return None


def freshness(samples, as_of, budget):
    if not samples:
        return {"state": "unknown"}
    end, number = max(samples)
    return {
        "state": "stale" if as_of - end > budget else "fresh",
        "crawler": number,
        "completed_tw": end.isoformat(),
        "age_s": int((as_of - end).total_seconds()),
    }


def summarize(directory, runs, releases, as_of, hours):
    if hours <= 0 or as_of.utcoffset() is None:
        raise ValueError("Expected a positive budget and timezone-aware as-of")
    budget = timedelta(hours=hours)
    crawls = []
    verified = []
    merges = []
    latest = {}
    failures = []
    for row in runs:
        if row.get("workflow") != "crawler" or not row.get("created_tw"):
            continue
        created = local(row["created_tw"])
        if created > as_of:
            continue
        number = int(row["number"])
        attempt = int(row["attempt"])
        jobs = jobs_for(directory, int(row["id"]), attempt)
        steps = steps_for([j for j in jobs if j.get("name") == "crawl-and-prepare"])
        end = completed(steps.get(STEPS["crawl_build"], {}), created, as_of)
        if end:
            crawls.append((end, number))
        status = {k: row.get(k) or "unknown" for k in ("result", *STEPS)}
        status.update(number=number, attempt=attempt)
        key = (number, attempt)
        latest[key] = status
        if status["result"] == "failure":
            reason = next(
                (k for k in STEPS if status[k].split("/")[0] == "failure"), "unknown"
            )
            failures.append((key, reason))
    pushes = {
        str(r["id"]): r
        for file in directory.glob("runs*.json")
        for r in records(file, "workflow_runs")
        if r.get("id") and r.get("event") == "push"
    }
    for release in releases:
        if (
            not release.get("crawler")
            or not release.get("merged_tw")
            or not release.get("merge_sha")
        ):
            continue
        number = int(release["crawler"])
        merged = local(release["merged_tw"])
        if merged > as_of:
            continue

        end = verification(
            directory, release, pushes.get(release.get("verification_id"), {}), as_of
        )
        merges.append((merged, number, bool(end)))
        if end:
            verified.append((end, number))
    report = {
        "as_of_tw": as_of.isoformat(),
        "budget_hours": hours,
        "latest_scheduled": latest[max(latest)] if latest else None,
        "last_failure": None,
        "crawl_build": freshness(crawls, as_of, budget),
        "latest_merge": None,
        "production": freshness(verified, as_of, budget),
    }
    if failures:
        (number, attempt), reason = max(failures)
        report["last_failure"] = {"number": number, "attempt": attempt, "stage": reason}
    if merges:
        merged, number, confirmed = max(merges)
        report["latest_merge"] = {
            "number": number,
            "merged_tw": merged.isoformat(),
            "verification": "verified" if confirmed else "unconfirmed",
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("runs", type=Path)
    parser.add_argument("releases", type=Path)
    parser.add_argument("--as-of", type=local, required=True)
    parser.add_argument("--budget-hours", type=int, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            summarize(
                args.metadata,
                read_csv(args.runs),
                read_csv(args.releases),
                args.as_of,
                args.budget_hours,
            ),
            indent=2,
        )
    )
