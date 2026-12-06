from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from charttruth.grade import grade, grade_prediction
from charttruth.parse import parse_model_response


@pytest.mark.parametrize(
    ("raw", "ans_type", "expected", "expect_err", "expect_refusal"),
    [
        ('{"answer": 42.5, "confidence": 0.9}', "number", 42.5, False, False),
        ('```json\n{"answer": "1,200", "confidence": 0.8}\n```', "number", 1200.0, False, False),
        ('{"answer": "$1.2k", "confidence": 0.7}', "number", 1200.0, False, False),
        ('{"answer": "45%", "confidence": 0.6}', "number", 45.0, False, False),
        ('{"answer": "yes.", "confidence": 0.95}', "bool", True, False, False),
        ('{"answer": "doesn\'t", "confidence": 0.8}', "bool", False, False, False),
        ('{"answer": "Pune.", "confidence": 0.9}', "category", "Pune", False, False),
        ('{"answer": ["A", "B", "C"], "confidence": 0.8}', "category_list", ["A", "B", "C"], False, False),
        ("I cannot determine the value because no image is visible.", "number", None, True, True),
        ("42", "number", 42.0, True, False),
    ],
)
def test_parser_table_driven(raw, ans_type, expected, expect_err, expect_refusal) -> None:
    parsed = parse_model_response(raw, ans_type)
    assert parsed.answer == expected
    assert parsed.format_error is expect_err
    assert parsed.refusal is expect_refusal


def test_grader_types() -> None:
    assert grade({"answer_type": "number", "gold": 100.0, "tolerance": 2.0}, 101.9)
    assert not grade({"answer_type": "number", "gold": 100.0, "tolerance": 2.0}, 102.5)
    assert not grade({"answer_type": "number", "gold": 100.0, "tolerance": 2.0}, None)
    assert not grade({"answer_type": "number", "gold": 100.0, "tolerance": 2.0}, "not-a-number")
    rel_out = grade_prediction({"answer_type": "number", "gold": 100.0, "tolerance_rel": 0.05}, 104.0)
    assert rel_out.correct
    assert rel_out.rel_err == pytest.approx(0.04)

    assert grade({"answer_type": "bool", "gold": True}, "yes.")
    assert not grade({"answer_type": "bool", "gold": True}, "maybe")
    assert grade({"answer_type": "count", "gold": 3}, "3")
    assert not grade({"answer_type": "count", "gold": 3}, 3.4)
    assert not grade({"answer_type": "count", "gold": 3}, "bad")

    assert grade({"answer_type": "category", "gold": "Pune-1"}, " pune-1 ")
    assert not grade({"answer_type": "category", "gold": "Pune-1"}, "")
    assert not grade({"answer_type": "category", "gold": "Pune-1"}, "Pune-2")

    out = grade_prediction({"answer_type": "category_list", "gold": ["A", "B", "C"]}, ["A", "C", "B"])
    assert not out.correct
    assert out.lcs_score == pytest.approx(2 / 3)
    out_ok = grade_prediction({"answer_type": "category_list", "gold": ["A", "B"]}, ["a", "b"])
    assert out_ok.correct
    assert out_ok.lcs_score == pytest.approx(1.0)
    out_bad = grade_prediction({"answer_type": "category_list", "gold": ["A", "B"]}, "A, B")
    assert not out_bad.correct
    assert out_bad.lcs_score == 0.0
    assert not grade({"answer_type": "unknown", "gold": "x"}, "x")


@given(
    gold=st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
    delta_frac=st.floats(min_value=-0.019, max_value=0.019, allow_nan=False, allow_infinity=False),
)
def test_numeric_grader_property(gold: float, delta_frac: float) -> None:
    tol = 0.02 * gold
    pred = gold + delta_frac * gold
    assert grade({"answer_type": "number", "gold": gold, "tolerance": tol}, pred)
