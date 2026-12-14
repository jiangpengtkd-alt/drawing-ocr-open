from inspector.evaluation import evaluate_items, load_items_file


def test_evaluate_items_reports_recall_parse_and_limit_accuracy():
    expected_items = [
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
    ]
    actual_items = [
        {
            "raw_text": "Φ7.9土0.05",
            "item_type": "diameter",
            "lower_limit": 7.85,
            "upper_limit": 7.95,
        },
        {
            "raw_text": "4.19 0/-0.1",
            "item_type": "linear",
            "lower_limit": 4.1,
            "upper_limit": 4.19,
        },
        {
            "raw_text": "SCALE 2:1",
            "item_type": "linear",
            "lower_limit": None,
            "upper_limit": None,
        },
    ]

    report = evaluate_items(actual_items, expected_items, sample_name="DEMO001")

    assert report.sample_name == "DEMO001"
    assert report.expected_count == 2
    assert report.actual_count == 3
    assert report.matched_count == 2
    assert report.dimension_recall == 1.0
    assert report.parse_accuracy == 1.0
    assert report.limit_accuracy == 0.5
    assert report.false_positive_count == 1
    assert report.missing_expected == []
    assert report.limit_mismatches[0]["raw_text"] == "4.19 0/-0.1"
    assert report.dimension_precision == 0.6667
    assert report.dimension_f1 == 0.8


def test_evaluate_items_reports_missing_expected_items():
    expected_items = [
        {"raw_text": "φ7.9±0.05", "item_type": "diameter", "lower_limit": 7.85, "upper_limit": 7.95},
        {"raw_text": "R0.3 TYP. 4x", "item_type": "radius", "lower_limit": None, "upper_limit": None},
    ]
    actual_items = [
        {"raw_text": "φ7.9±0.05", "item_type": "diameter", "lower_limit": 7.85, "upper_limit": 7.95},
    ]

    report = evaluate_items(actual_items, expected_items)

    assert report.dimension_recall == 0.5
    assert report.missing_expected == ["R0.3 TYP. 4x"]


def test_evaluate_items_can_match_same_page_bbox_and_type_when_text_differs():
    expected_items = [
        {
            "raw_text": "φ7.9±0.05",
            "item_type": "diameter",
            "page": 1,
            "bbox": {"x": 100, "y": 80, "w": 90, "h": 32},
            "lower_limit": 7.85,
            "upper_limit": 7.95,
        }
    ]
    actual_items = [
        {
            "raw_text": "DIA 7.9 +/-0.05",
            "item_type": "diameter",
            "page": 1,
            "bbox": {"x": 104, "y": 82, "w": 92, "h": 31},
            "lower_limit": 7.85,
            "upper_limit": 7.95,
        }
    ]

    report = evaluate_items(actual_items, expected_items)

    assert report.matched_count == 1
    assert report.dimension_recall == 1.0
    assert report.dimension_precision == 1.0
    assert report.dimension_f1 == 1.0
    assert report.missing_expected == []
    assert report.false_positives == []


def test_evaluate_items_honors_configurable_limit_tolerance():
    expected_items = [
        {
            "raw_text": "4.19 0/-0.1",
            "item_type": "linear",
            "lower_limit": 4.09,
            "upper_limit": 4.19,
        }
    ]
    actual_items = [
        {
            "raw_text": "4.19 0/-0.1",
            "item_type": "linear",
            "lower_limit": 4.1,
            "upper_limit": 4.19,
        }
    ]

    strict_report = evaluate_items(actual_items, expected_items)
    loose_report = evaluate_items(actual_items, expected_items, limit_tolerance=0.02)

    assert strict_report.limit_accuracy == 0.0
    assert strict_report.limit_mismatches
    assert loose_report.limit_accuracy == 1.0
    assert loose_report.limit_mismatches == []


def test_evaluate_items_empty_expected_counts_actual_as_false_positive():
    report = evaluate_items(
        [{"raw_text": "SCALE 2:1", "item_type": "linear"}],
        [],
    )

    assert report.expected_count == 0
    assert report.actual_count == 1
    assert report.dimension_recall == 1.0
    assert report.dimension_precision == 0.0
    assert report.dimension_f1 == 0.0
    assert report.false_positive_count == 1


def test_load_items_file_accepts_service_result_or_plain_list(tmp_path):
    service_result = tmp_path / "service.json"
    service_result.write_text(
        """
        {
          "items": [
            {"raw_text": "φ7.9±0.05", "item_type": "diameter", "lower_limit": 7.85, "upper_limit": 7.95}
          ]
        }
        """,
        encoding="utf-8",
    )
    plain_list = tmp_path / "expected.json"
    plain_list.write_text(
        """
        [
          {"raw_text": "4.19 0/-0.1", "item_type": "linear", "lower_limit": 4.09, "upper_limit": 4.19}
        ]
        """,
        encoding="utf-8",
    )

    assert load_items_file(service_result)[0].raw_text == "φ7.9±0.05"
    assert load_items_file(plain_list)[0].raw_text == "4.19 0/-0.1"
