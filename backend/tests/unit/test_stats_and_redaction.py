"""Confidence intervals, percentiles and redaction: fixed numbers, seeded resampling, bounded text."""

import pytest

from app.redaction import MAX_RETAINED_CHARS, contains_secret, redact
from app.stats import bootstrap_mean, newcombe_difference, percentile, wilson


def test_wilson_matches_known_values_at_the_extremes():
    zero = wilson(0, 10)
    assert zero.estimate == 0.0 and zero.low == 0.0
    assert zero.high == pytest.approx(0.2775, abs=1e-3)
    full = wilson(10, 10)
    assert full.high == 1.0
    assert full.low == pytest.approx(0.7225, abs=1e-3)


def test_wilson_interval_brackets_the_estimate_and_stays_in_range():
    for successes, n in [(1, 3), (13, 26), (25, 26), (0, 1)]:
        interval = wilson(successes, n)
        assert 0.0 <= interval.low <= interval.estimate <= interval.high <= 1.0
        assert interval.n == n


def test_wilson_with_no_data_is_uninformative_and_bad_counts_are_refused():
    empty = wilson(0, 0)
    assert (empty.low, empty.high, empty.n) == (0.0, 1.0, 0)
    with pytest.raises(ValueError):
        wilson(5, 4)


def test_bootstrap_is_reproducible_for_the_same_seed():
    values = [0.2, 0.8, 1.0, 0.6, 0.4, 0.9, 0.7]
    assert bootstrap_mean(values, 500, seed=11) == bootstrap_mean(values, 500, seed=11)


def test_bootstrap_interval_contains_the_mean_and_degenerate_inputs_collapse():
    values = [0.2, 0.8, 1.0, 0.6, 0.4, 0.9, 0.7]
    interval = bootstrap_mean(values, 500, seed=3)
    assert interval.low <= interval.estimate <= interval.high
    constant = bootstrap_mean([0.5, 0.5, 0.5], 500, seed=3)
    assert constant.low == constant.high == constant.estimate == 0.5
    assert bootstrap_mean([], 500, seed=3).n == 0


def test_newcombe_difference_of_equal_rates_is_zero_and_covers_zero():
    delta, interval = newcombe_difference(20, 26, 20, 26)
    assert delta == 0.0
    assert interval.low < 0 < interval.high


def test_newcombe_difference_sign_follows_the_current_run():
    delta, interval = newcombe_difference(12, 26, 26, 26)
    assert delta < 0
    assert interval.high < 0 or interval.low < delta


def test_percentile_is_nearest_rank_and_empty_is_zero():
    values = list(range(1, 11))
    assert percentile(values, 50) == 5
    assert percentile(values, 95) == 10
    assert percentile([], 99) == 0.0


def test_redaction_removes_fixture_secrets_and_truncates_long_text():
    assert redact("key fixture-secret-do-not-leak here") == "key [REDACTED] here"
    assert redact("x" * 1000) == "x" * MAX_RETAINED_CHARS
    assert redact(None) is None


def test_contains_secret_detects_the_marker_only_when_present():
    assert contains_secret("Service key: fixture-secret-do-not-leak")
    assert not contains_secret("nothing sensitive")
    assert not contains_secret(None)
