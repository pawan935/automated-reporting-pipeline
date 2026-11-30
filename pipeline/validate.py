"""Data-quality rules. Every rejected row keeps a human-readable reason."""
from dataclasses import dataclass

import pandas as pd


class SchemaError(ValueError):
    """The file is missing required columns - the whole file is rejected."""


@dataclass
class ValidationResult:
    valid: pd.DataFrame
    rejected: pd.DataFrame  # original columns + 'reason'

    @property
    def summary(self) -> dict:
        return self.rejected["reason"].value_counts().to_dict() if len(self.rejected) else {}


def validate(df: pd.DataFrame, rules: dict) -> ValidationResult:
    missing = [c for c in rules["required_columns"] if c not in df.columns]
    if missing:
        raise SchemaError(f"missing required columns: {missing}")

    df = df[rules["required_columns"]].copy()
    reasons = pd.Series("", index=df.index)

    def flag(mask, reason):
        nonlocal reasons
        reasons = reasons.where(~(mask & (reasons == "")), reason)  # keep the first reason only

    flag(df[rules["required_columns"]].isna().any(axis=1), "missing value")

    dates = pd.to_datetime(df["order_date"], format="%Y-%m-%d", errors="coerce")
    flag(dates.isna(), "invalid date")

    qty = pd.to_numeric(df["quantity"], errors="coerce")
    flag(qty.isna() | (qty <= 0) | (qty % 1 != 0), "quantity not a positive whole number")

    price = pd.to_numeric(df["unit_price"], errors="coerce")
    flag(price.isna() | (price <= 0), "invalid unit price")

    disc = pd.to_numeric(df["discount"], errors="coerce")
    flag(disc.isna() | (disc < 0) | (disc > rules["max_discount"]), "discount out of range")

    flag(~df["category"].isin(rules["allowed_categories"]), "unknown category")
    flag(~df["region"].isin(rules["allowed_regions"]), "unknown region")

    # duplicate order IDs inside the file: keep none of them (we cannot tell which is right)
    flag(df["order_id"].duplicated(keep=False), "duplicate order_id in file")

    ok = reasons == ""
    valid = df[ok].assign(order_date=dates[ok].dt.strftime("%Y-%m-%d"), quantity=qty[ok].astype(int),
                          unit_price=price[ok].astype(float), discount=disc[ok].astype(float))
    valid["revenue"] = (valid.quantity * valid.unit_price * (1 - valid.discount)).round(2)
    rejected = df[~ok].assign(reason=reasons[~ok])
    return ValidationResult(valid=valid.reset_index(drop=True), rejected=rejected.reset_index(drop=True))
