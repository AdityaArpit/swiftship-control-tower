"""Versioned synthetic contract and operating limits."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PositiveInt, model_validator

ROOT = Path(__file__).resolve().parents[1]


def _decimal(value: object) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("Quote decimal values in YAML to preserve exact precision")
    try:
        number = Decimal(value)
    except ArithmeticError as exc:
        raise ValueError("Invalid decimal") from exc
    if not number.is_finite():
        raise ValueError("Expected a finite decimal")
    return number


Rate = Annotated[Decimal, Field(gt=0, le=1), BeforeValidator(_decimal)]
FX = Annotated[Decimal, Field(gt=0), BeforeValidator(_decimal)]


class Rules(BaseModel):
    """Reject incomplete policies before opening the database."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, str_strip_whitespace=True)

    version: str = Field(min_length=1)
    cohort_start: date
    cohort_end: date
    as_of: datetime
    source_timezone: Literal["UTC"]
    promise_day_end: Annotated[time, BeforeValidator(lambda s: time.fromisoformat(str(s)))]
    seed: int
    carriers: dict[str, Annotated[str, Field(min_length=1)]]
    fx_usd: dict[str, FX]
    penalty_rates: dict[str, Rate]
    rounding: Literal["ROUND_HALF_UP"]
    invoice_tolerance_cents: int = Field(ge=0)
    cancellation_fee_cents: int = Field(ge=0, le=0)
    default_service: Literal["Freight"]
    stall_hours: PositiveInt
    receipt_hours: PositiveInt
    backlog_count: PositiveInt
    backlog_rate: Rate
    backlog_min_rows: PositiveInt
    max_file_bytes: PositiveInt
    max_rows: PositiveInt

    @model_validator(mode="after")
    def check_contract(self) -> Self:
        if self.as_of.utcoffset() != timedelta(0) or self.promise_day_end.tzinfo:
            raise ValueError("Use a UTC snapshot and a plain UTC day-end time")
        if (self.cohort_end - self.cohort_start).days != 29 or self.as_of.date() <= self.cohort_end:
            raise ValueError("Expected a complete 30-day cohort before the snapshot")
        if self.fx_usd.keys() != {"USD", "EUR", "GBP", "INR"} or self.fx_usd["USD"] != 1:
            raise ValueError("Expected USD at par plus EUR, GBP and INR")
        if self.penalty_rates.keys() != {"Enterprise", "Standard"}:
            raise ValueError("Both Enterprise and Standard penalties are required")
        if self.carriers.keys() != {"C01", "C02", "C03", "C04"}:
            raise ValueError("Expected carriers C01 through C04")
        return self


def load_rules(path: Path = ROOT / "config/business_rules.yaml") -> Rules:
    """Load repository-relative YAML, with field-level validation errors."""
    return Rules.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
