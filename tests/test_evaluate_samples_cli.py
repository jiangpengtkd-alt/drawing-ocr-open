from __future__ import annotations

import json
import subprocess
import sys


def test_evaluate_samples_cli_writes_report(tmp_path):
    expected_dir = tmp_path / "expected"
    results_dir = tmp_path / "results"
    report_path = tmp_path / "evaluation_report.json"
    expected_dir.mkdir()
    results_dir.mkdir()

    (expected_dir / "DEMO001.json").write_text(
        json.dumps(
            [
                {
                    "raw_text": "φ7.9±0.05",
                    "item_type": "diameter",
                    "lower_limit": 7.85,
                    "upper_limit": 7.95,
                },
                {
                    "raw_text": "4.19 0/-0.1",
                    "item_type": "linear",
                    "lower_limit": 4.09,
                    "upper_limit": 4.19,
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (results_dir / "DEMO001.json").write_text(
        json.dumps(
            {
                "items": [
                    {
                        "raw_text": "Φ7.9土0.05",
                        "item_type": "diameter",
                        "lower_limit": 7.85,
                        "upper_limit": 7.95,
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluate_samples.py",
            "--expected-dir",
            str(expected_dir),
            "--results-dir",
            str(results_dir),
            "--output",
            str(report_path),
        ],
        cwd=tmp_path.parents[0] / "ORC" if (tmp_path.parents[0] / "ORC").exists() else None,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "DEMO001" in completed.stdout
    assert "dimension_recall=0.5" in completed.stdout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["summary"]["sample_count"] == 1
    assert report["summary"]["average_dimension_recall"] == 0.5
    assert report["samples"][0]["missing_expected"] == ["4.19 0/-0.1"]


def test_evaluate_samples_cli_fails_when_expected_has_no_result(tmp_path):
    expected_dir = tmp_path / "expected"
    results_dir = tmp_path / "results"
    expected_dir.mkdir()
    results_dir.mkdir()
    (expected_dir / "missing.json").write_text("[]", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluate_samples.py",
            "--expected-dir",
            str(expected_dir),
            "--results-dir",
            str(results_dir),
        ],
        cwd=tmp_path.parents[0] / "ORC" if (tmp_path.parents[0] / "ORC").exists() else None,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 2
    assert "No result file for expected sample: missing" in completed.stderr


def test_evaluate_samples_cli_fails_under_metric_threshold(tmp_path):
    expected_dir = tmp_path / "expected"
    results_dir = tmp_path / "results"
    expected_dir.mkdir()
    results_dir.mkdir()

    (expected_dir / "sample.json").write_text(
        json.dumps(
            [
                {"raw_text": "φ7.9±0.05", "item_type": "diameter"},
                {"raw_text": "4.19 0/-0.1", "item_type": "linear"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (results_dir / "sample.json").write_text(
        json.dumps(
            {
                "items": [
                    {"raw_text": "φ7.9±0.05", "item_type": "diameter"},
                    {"raw_text": "SCALE 2:1", "item_type": "linear"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluate_samples.py",
            "--expected-dir",
            str(expected_dir),
            "--results-dir",
            str(results_dir),
            "--fail-under-recall",
            "0.8",
            "--fail-under-f1",
            "0.8",
        ],
        cwd=tmp_path.parents[0] / "ORC" if (tmp_path.parents[0] / "ORC").exists() else None,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 1
    assert "dimension_recall below threshold" in completed.stderr
    assert "dimension_f1 below threshold" in completed.stderr


def test_evaluate_samples_cli_fails_empty_samples_when_thresholds_enabled(tmp_path):
    expected_dir = tmp_path / "expected"
    results_dir = tmp_path / "results"
    expected_dir.mkdir()
    results_dir.mkdir()

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluate_samples.py",
            "--expected-dir",
            str(expected_dir),
            "--results-dir",
            str(results_dir),
            "--fail-under-recall",
            "0.75",
        ],
        cwd=tmp_path.parents[0] / "ORC" if (tmp_path.parents[0] / "ORC").exists() else None,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 1
    assert "No evaluation samples found; fail-under checks require at least one expected sample." in completed.stderr
