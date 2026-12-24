import json

import pytest

from scripts.schedule_health import BROWSER, CANONICAL, summarize
from scripts.schedule_report import STEPS, local


def test_no_evidence(tmp_path):
    as_of = local("2026-12-24T09:30:00+08:00")
    with pytest.raises(ValueError):
        summarize(tmp_path, [], [], as_of, 0)
    report = summarize(tmp_path, [], [], as_of, 24)
    assert report["latest_scheduled"] is report["latest_merge"] is None
    assert report["crawl_build"] == report["production"] == {"state": "unknown"}


def test_snapshot(tmp_path):
    def write(name, data):
        (tmp_path / name).write_text(json.dumps(data))

    def step(name, minute):
        return dict(
            name=name, conclusion="success", completed_at=f"2026-12-21T23:{minute}:00Z"
        )

    def job(run_id, name, steps):
        return dict(
            run_id=run_id, name=name, run_attempt=1, conclusion="success", steps=steps
        )

    as_of = local("2026-12-23T07:39:00+08:00")
    crawl = dict(
        workflow="crawler",
        number="401",
        id="10",
        attempt="1",
        created_tw="2026-12-21T23:29:00Z",
        result="success",
    )
    runs = [
        dict(crawl, number="402", id="11", result="failure", gate="failure/6"),
        crawl,
    ]
    release = dict(
        crawler="401",
        quality="success",
        merged_tw="2026-12-21T23:37:00Z",
        merge_sha="abc",
        verification_id="12",
        canonical="success/90",
        browser="success/2",
    )
    push = dict(
        id=12,
        run_attempt=1,
        head_sha="abc",
        head_branch="main",
        event="push",
        path=".github/workflows/verify-production.yml",
        created_at=release["merged_tw"],
    )
    write("runs.json", {"workflow_runs": [push]})
    write("10.json", {"jobs": [job(10, "notify", None)]})
    write("12.json", {"jobs": [job(12, "notify", [])]})
    report = summarize(tmp_path, [crawl], [release], as_of, 24)
    assert report["latest_scheduled"]["result"] == "success"
    assert report["production"]["state"] == report["crawl_build"]["state"] == "unknown"
    assert report["latest_merge"]["verification"] == "unconfirmed"
    write(
        "10.json",
        {"jobs": [job(10, "crawl-and-prepare", [step(STEPS["crawl_build"], 34)])]},
    )
    verify = job(12, "verify", [step(CANONICAL, 38), step(BROWSER, 39)])
    write("12.json", {"jobs": [verify]})
    report = summarize(tmp_path, runs, [release], as_of, 24)
    assert report["last_failure"] == {"number": 402, "attempt": 1, "stage": "gate"}
    assert report["production"]["state"] == "fresh"
    assert report["production"]["age_s"] == 86400
    assert report["crawl_build"]["state"] == "stale"
    assert report["latest_merge"]["verification"] == "verified"
    assert (
        summarize(tmp_path, runs, [release], as_of, 23)["production"]["state"]
        == "stale"
    )
    for wrong in [dict(release, merge_sha="xyz"), dict(release, browser="skipped")]:
        assert (
            summarize(tmp_path, runs, [wrong], as_of, 24)["production"]["state"]
            == "unknown"
        )
    for bad in [
        dict(verify, steps=verify["steps"][:1]),
        dict(verify, run_attempt=2),
        dict(verify, conclusion=None),
    ]:
        write("12.json", {"jobs": [bad]})
        assert (
            summarize(tmp_path, runs, [release], as_of, 24)["production"]["state"]
            == "unknown"
        )
