import csv
import json
from pathlib import Path

import pytest

from scripts.schedule_report import SLOTS, local, main, previous_slot


def test_schedule_contract():
    directory = Path(__file__).resolve().parents[1] / ".github/workflows"
    schedules = {
        p.stem: p.read_text(encoding="utf-8")
        for p in directory.glob("*.yml")
        if "  schedule:" in p.read_text(encoding="utf-8")
    }
    assert schedules.keys() == SLOTS.keys()
    for name, (hour, minute, weekday) in SLOTS.items():
        workflow = schedules[name]
        if name == "crawler":
            assert "timezone:" not in workflow
            hour = (hour - 8) % 24
        else:
            assert 'timezone: "Asia/Taipei"' in workflow
        day = "*" if weekday is None else weekday + 1
        assert workflow.count("cron:") == 1
        assert f'cron: "{minute} {hour} * * {day}"' in workflow


def test_previous_monday():
    stamp = local("2026-12-14T17:50:47Z")
    assert (
        previous_slot("source-audit", stamp).isoformat() == "2026-12-14T10:30:00+08:00"
    )
    assert previous_slot("crawler", local("2026-12-14T16:59:59Z")).day == 14
    with pytest.raises(ValueError):
        local("2026-12-14T00:00:00")


@pytest.mark.parametrize("fields", [{"steps": []}, {"steps": None}, {}])
def test_attempts_and_skipped_stages(tmp_path, capsys, fields):
    run = dict(
        id=10,
        run_number=403,
        run_attempt=1,
        path=".github/workflows/crawler.yml",
        head_branch="main",
        event="schedule",
        created_at="2026-12-23T21:52:01Z",
        conclusion="failure",
    )
    runs = [
        run,
        run,
        dict(run, event="workflow_dispatch"),
        dict(run, run_attempt=2),
        dict(run, id=11),
    ]
    (tmp_path / "runs.json").write_text(json.dumps({"workflow_runs": runs}))
    jobs = [
        dict(
            run_id=10,
            run_attempt=1,
            name="crawl-and-prepare",
            started_at="2026-12-23T21:52:06Z",
            conclusion="failure",
            steps=[
                dict(
                    name="Run pre-crawl quality gate",
                    started_at="2026-12-23T21:52:20Z",
                    completed_at="2026-12-23T21:52:26Z",
                    conclusion="failure",
                ),
                dict(name="Crawl, validate, and build", conclusion="skipped"),
            ],
        ),
        dict(
            run_id=10,
            run_attempt=1,
            name="publish-data-pr",
            conclusion="skipped",
            **fields,
        ),
    ]
    (tmp_path / "10.json").write_text(json.dumps({"jobs": jobs}))
    main(tmp_path)
    first, retry, missing = csv.DictReader(capsys.readouterr().out.splitlines())
    assert first["offset_s"] == "17521"
    assert first["first_job_after_creation_s"] == "5"
    assert first["gate"] == "failure/6"
    assert first["crawl_build"] == first["publish"] == "skipped"
    assert retry["first_job_after_creation_s"] == retry["gate"] == missing["gate"] == ""


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"jobs": None},
        {"jobs": []},
        {
            "jobs": [
                {
                    "run_id": 10,
                    "run_attempt": 1,
                    "name": "publish-data-pr",
                    "conclusion": "skipped",
                }
            ]
        },
    ],
)
def test_absent_results_and_wrong_attempt(tmp_path, capsys, data):
    run = dict(
        id=10,
        run_number=1,
        run_attempt=2,
        path="crawler.yml",
        event="schedule",
        head_branch="main",
        created_at="2026-12-23T21:52:01Z",
    )
    (tmp_path / "runs.json").write_text(
        json.dumps(
            {
                "workflow_runs": [
                    run,
                    {},
                    dict(run, id=11, status="queued", conclusion=None),
                ]
            }
        )
    )
    (tmp_path / "runs-empty.json").write_text('{"workflow_runs":null}')
    (tmp_path / "10.json").write_text(json.dumps(data))
    main(tmp_path)
    row, queued = csv.DictReader(capsys.readouterr().out.splitlines())
    assert row["result"] == "unknown" and queued["result"] == "pending"
    assert row["publish"] == row["first_job_after_creation_s"] == ""
    (tmp_path / "10-2.json").write_text(
        json.dumps(
            {
                "jobs": [
                    dict(
                        run_id=10,
                        run_attempt=2,
                        steps=[{"name": "Run pre-crawl quality gate"}],
                    ),
                    dict(
                        run_id=10,
                        run_attempt=2,
                        name="publish-data-pr",
                        conclusion="skipped",
                    ),
                ]
            }
        )
    )
    main(tmp_path)
    row = next(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert row["gate"] == "unknown" and row["publish"] == "skipped"
