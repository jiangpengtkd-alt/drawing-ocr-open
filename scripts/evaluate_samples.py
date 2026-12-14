from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from inspector.evaluation import EvaluationReport, evaluate_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate drawing-inspector sample results.")
    parser.add_argument("--expected-dir", type=Path, default=Path("samples/expected"))
    parser.add_argument("--results-dir", type=Path, default=Path("samples/results"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--limit-tolerance", type=float, default=0.000001)
    parser.add_argument("--fail-under-recall", type=float, default=None)
    parser.add_argument("--fail-under-limit-accuracy", type=float, default=None)
    parser.add_argument("--fail-under-f1", type=float, default=None)
    parser.add_argument(
        "--allow-empty-samples",
        action="store_true",
        help="Allow fail-under checks to pass when no expected sample JSON files exist.",
    )
    args = parser.parse_args(argv)

    try:
        reports = evaluate_sample_dirs(
            args.expected_dir,
            args.results_dir,
            limit_tolerance=args.limit_tolerance,
        )
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    payload = build_report_payload(reports)
    for report in reports:
        print(
            f"{report.sample_name}: "
            f"dimension_recall={report.dimension_recall} "
            f"dimension_precision={report.dimension_precision} "
            f"dimension_f1={report.dimension_f1} "
            f"parse_accuracy={report.parse_accuracy} "
            f"limit_accuracy={report.limit_accuracy} "
            f"false_positive_count={report.false_positive_count}"
        )
    print(
        "summary: "
        f"sample_count={payload['summary']['sample_count']} "
        f"average_dimension_recall={payload['summary']['average_dimension_recall']} "
        f"average_limit_accuracy={payload['summary']['average_limit_accuracy']}"
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    if (
        payload["summary"]["sample_count"] == 0
        and not args.allow_empty_samples
        and _has_threshold_checks(args.fail_under_recall, args.fail_under_limit_accuracy, args.fail_under_f1)
    ):
        print(
            "No evaluation samples found; fail-under checks require at least one expected sample.",
            file=sys.stderr,
        )
        return 1
    failures = _threshold_failures(
        payload["summary"],
        fail_under_recall=args.fail_under_recall,
        fail_under_limit_accuracy=args.fail_under_limit_accuracy,
        fail_under_f1=args.fail_under_f1,
    )
    for failure in failures:
        print(failure, file=sys.stderr)
    if failures:
        return 1
    return 0


def evaluate_sample_dirs(
    expected_dir: Path,
    results_dir: Path,
    limit_tolerance: float = 0.000001,
) -> list[EvaluationReport]:
    expected_files = sorted(expected_dir.glob("*.json"))
    if not expected_files:
        return []

    reports: list[EvaluationReport] = []
    for expected_file in expected_files:
        result_file = results_dir / expected_file.name
        if not result_file.exists():
            raise FileNotFoundError(f"No result file for expected sample: {expected_file.stem}")
        reports.append(
            evaluate_files(
                result_file,
                expected_file,
                sample_name=expected_file.stem,
                limit_tolerance=limit_tolerance,
            )
        )
    return reports


def build_report_payload(reports: list[EvaluationReport]) -> dict:
    return {
        "summary": {
            "sample_count": len(reports),
            "average_dimension_recall": _average([report.dimension_recall for report in reports]),
            "average_dimension_precision": _average(
                [report.dimension_precision for report in reports]
            ),
            "average_dimension_f1": _average([report.dimension_f1 for report in reports]),
            "average_parse_accuracy": _average([report.parse_accuracy for report in reports]),
            "average_limit_accuracy": _average([report.limit_accuracy for report in reports]),
            "total_false_positive_count": sum(report.false_positive_count for report in reports),
        },
        "samples": [report.model_dump(mode="json") for report in reports],
    }


def _average(values: list[float]) -> float:
    if not values:
        return 1.0
    return round(sum(values) / len(values), 4)


def _threshold_failures(
    summary: dict,
    fail_under_recall: float | None,
    fail_under_limit_accuracy: float | None,
    fail_under_f1: float | None,
) -> list[str]:
    checks = [
        ("dimension_recall", summary["average_dimension_recall"], fail_under_recall),
        ("limit_accuracy", summary["average_limit_accuracy"], fail_under_limit_accuracy),
        ("dimension_f1", summary["average_dimension_f1"], fail_under_f1),
    ]
    failures = []
    for label, actual, threshold in checks:
        if threshold is not None and actual < threshold:
            failures.append(f"{label} below threshold: actual={actual} threshold={threshold}")
    return failures


def _has_threshold_checks(*thresholds: float | None) -> bool:
    return any(threshold is not None for threshold in thresholds)


if __name__ == "__main__":
    raise SystemExit(main())
