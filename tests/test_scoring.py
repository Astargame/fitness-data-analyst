"""Tests for src/scoring.py, each a case where the right verdict is known in advance.
Includes known-bad cases, so we know the scorer can say "wrong"."""
from src.scoring import score


def test_identical_is_correct():
    assert score([(33,)], [(33,)])[0]


def test_extra_column_is_correct():
    assert score([(6962181067,)], [(6962181067, 30)])[0]


def test_columns_in_different_order_are_correct():
    assert score([(1, 5.5), (2, 7.25)], [(7.25, 2), (5.5, 1)])[0]


def test_rounding_to_2dp():
    assert score([(55.8536585,)], [(55.85,)])[0]
    assert not score([(55.85,)], [(55.86,)])[0]


def test_number_as_text_counts_as_number():
    assert score([(17,)], [("17",)])[0]
    assert score([(2,)], [(2.0,)])[0]


def test_row_order_ignored_unless_ordered():
    gold, pred = [(1,), (2,), (3,)], [(3,), (1,), (2,)]
    assert score(gold, pred, ordered=False)[0]
    assert not score(gold, pred, ordered=True)[0]


def test_wrong_value_is_wrong():
    assert not score([(72,)], [(940,)])[0]


def test_missing_row_is_wrong():
    assert not score([(1,), (2,)], [(1,)])[0]


def test_missing_gold_column_is_wrong():
    assert not score([(1, 5.5)], [(1,)])[0]


def test_values_in_wrong_rows_is_wrong():
    """Each column matches on its own, but the pairs are mixed up: must be wrong."""
    gold = [(1, "a"), (2, "b")]
    pred = [(1, "b"), (2, "a")]
    assert not score(gold, pred)[0]


def test_failed_query_is_wrong():
    assert not score([(33,)], None)[0]


def test_text_answers():
    assert score([("2016-05-01",)], [("2016-05-01",)])[0]
    assert not score([("2016-05-01",)], [("2016-05-02",)])[0]
