from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.config import ROOT, load_rules


def test_policy():
    rules = load_rules()
    assert rules.as_of == datetime(2026, 12, 31, tzinfo=UTC)
    assert rules.fx_usd["INR"] == Decimal("0.012")
    assert rules.penalty_rates == {"Enterprise": Decimal(".05"), "Standard": Decimal(".02")}
    assert rules.invoice_tolerance_cents == 100
    assert rules.stall_hours == 48


@pytest.mark.parametrize("old,new", [
    ('"0.012"', '0.012'), ('"1.00"', '"0"'), ('"0.05"', '"NaN"'),
    ("00:00:00Z", "00:00:00"), ("12-30", "12-29"), ("max_rows: 5000", "max_rows: -1"),
    ("Enterprise:", "Business:"), ("stall_hours:", "typo:"),
])
def test_invalid_rules(tmp_path, old, new):
    file = tmp_path / "rules.yaml"
    file.write_text((ROOT / "config/business_rules.yaml").read_text().replace(old, new))
    with pytest.raises(ValidationError):
        load_rules(file)
