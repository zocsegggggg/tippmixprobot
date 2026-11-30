from datetime import date

import pytest

from fiai.compliance import ManualRules
from fiai.domain import Leg
from fiai.slips import Compliance


def test_manual_rules_never_assert_live_verification():
    raw = {
        "service": "Tippmix",
        "rule_id": "local-test",
        "version": "1",
        "source": "https://www.tippmix.hu/",
        "reviewed": "2025-01-01",
        "valid_from": "2025-01-01",
        "valid_until": "2025-12-31",
        "min_legs": 1,
        "max_legs": 4,
        "allow_same_match": False,
        "forbidden_pairs": [["1", "2"]],
    }
    rules = ManualRules.parse(raw)
    first = Leg("a", "1")
    now = date(2025, 7, 1)
    assert rules.check([first], now)[0] == Compliance.UNKNOWN
    assert rules.check([first, Leg("a", "O2.5")], now)[0] == Compliance.REJECTED
    assert rules.check([first, Leg("b", "2")], now)[0] == Compliance.REJECTED
    assert rules.check([first], date(2026, 1, 1))[0] == Compliance.EXPIRED
    with pytest.raises(ValueError, match="hivatalos"):
        ManualRules.parse(dict(raw, source="https://www.tippmix.hu.example.com"))
