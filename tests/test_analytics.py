from dataclasses import replace
from datetime import timedelta
from math import isclose

import pytest

from fiai.analytics import backtest, forecast, hits, team_summary
from fiai.demo import demo_matches
from fiai.domain import Leg
from fiai.slips import Compliance, evaluate, odds_statistics, probability_band


@pytest.fixture
def fixture():
    rows = demo_matches()
    return rows[-3], rows


def test_probability_mass_and_complements(fixture):
    target, rows = fixture
    model = forecast(target, rows)
    assert isclose(sum(p for _, _, p in model.grid), 1)
    probabilities = model.probabilities()
    assert isclose(sum(probabilities[m] for m in ("1", "X", "2")), 1)
    for left, right in [
        ("1", "X2"),
        ("X", "12"),
        ("U2.5", "O2.5"),
        ("BTTS", "NO_BTTS"),
        ("H-1.5", "A+1.5"),
    ]:
        assert isclose(probabilities[left] + probabilities[right], 1)


def test_time_and_source_leakage(fixture):
    target, rows = fixture
    baseline = forecast(target, rows)
    later = replace(
        target, home_goals=99, away_goals=0, day=target.day + timedelta(days=1)
    )
    same_day = replace(later, day=target.day)
    wrong_source = replace(later, source="manual", day=rows[-4].day)
    other_league = replace(later, league="other", day=rows[-4].day)
    assert (
        forecast(target, rows + [later, same_day, wrong_source, other_league])
        == baseline
    )
    summary = team_summary(target, rows, target.home)
    assert summary["matches"] == summary["wins"] + summary["draws"] + summary["losses"]


def test_small_sample_withholds_forecast(fixture):
    target, rows = fixture
    with pytest.raises(ValueError, match="24 ligaeredmény"):
        forecast(target, rows[-10:])


def test_monte_carlo_reproducible_and_close(fixture):
    target, rows = fixture
    model = forecast(target, rows)
    results = model.simulate(runs=20000, seed=2026)
    assert model.simulate(runs=20000, seed=2026) == results
    for key, (p, low, high) in results.items():
        assert 0 <= low <= p <= high <= 1
        assert abs(p - model.probability(key)) < 0.02


def test_joint_probability_and_assumptions(fixture):
    target, rows = fixture
    model = forecast(target, rows)
    second = rows[-2]
    forecasts = {target.id: model, second.id: model}
    legs = [Leg(target.id, "1"), Leg(target.id, "O2.5")]
    value = evaluate(legs, forecasts)
    assert value.compliance is Compliance.UNKNOWN
    assert not value.independence_assumed
    assert isclose(
        value.probability, sum(p for h, a, p in model.grid if h > a and h + a > 2)
    )
    assert (
        evaluate([Leg(target.id, "1"), Leg(target.id, "2")], forecasts).probability == 0
    )
    assert evaluate([legs[0], Leg(second.id, "O2.5")], forecasts).independence_assumed
    with pytest.raises(ValueError):
        evaluate([legs[0], legs[0]], forecasts)
    with pytest.raises(ValueError):
        hits("invalid", 1, 0)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.499999, None),
        (0.50, "50%+"),
        (0.599999, "50%+"),
        (0.60, "60%+"),
        (0.70, "70%+"),
        (0.80, "80%+"),
        (0.90, "80%+"),
        (1, "80%+"),
    ],
)
def test_bands_without_rounding(value, expected):
    assert probability_band(value, calibrated=True) == expected
    assert probability_band(value, calibrated=False) is None


def test_odds_and_backtest(fixture):
    _, rows = fixture
    margin, implied = odds_statistics([1.8, 2.1])
    assert margin > 0 and isclose(sum(implied), 1)
    result = backtest(rows)
    assert result["evaluated"] > 0
    assert result["evaluated"] + result["skipped"] == sum(m.finished for m in rows)
    assert sum(n for _, n, _, _ in result["bins"]) == result["evaluated"] * 3


def test_calibration_uses_later_holdout():
    from datetime import date

    from fiai.analytics import calibration_trial, temperature_scale

    day = date(2020, 1, 1)
    rows = [
        (
            day + timedelta(days=i),
            {"1": 0.80, "X": 0.10, "2": 0.10},
            ("1", "X", "2")[i % 3],
        )
        for i in range(120)
    ]
    trial = calibration_trial(rows)
    assert trial["calibration_count"] == 80 and trial["holdout_count"] == 40
    assert trial["holdout_start"] == rows[80][0].isoformat()
    assert trial["calibrated_log_loss"] < trial["raw_log_loss"]
    assert isclose(sum(temperature_scale(rows[0][1], 1.2).values()), 1)
    assert calibration_trial(rows[:79]) is None


def test_elo_probabilities_and_dixon_coles_mass(fixture):
    from fiai.analytics import history
    from fiai.challengers import elo_1x2, low_score_weight

    target, rows = fixture
    earlier = history(target, rows)
    result = elo_1x2(target, earlier)
    assert result == elo_1x2(target, list(reversed(earlier)))
    assert set(result) == {"1", "X", "2"} and isclose(sum(result.values()), 1)
    model = forecast(target, rows)
    assert isclose(
        sum(
            p * low_score_weight(h, a, model.lambda_home, model.lambda_away, -0.1)
            for h, a, p in model.grid
        ),
        1,
    )
