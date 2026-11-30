import pandas as pd
import pytest

from pipeline.validate import SchemaError, validate

RULES = {
    "required_columns": ["order_id", "order_date", "region", "product", "category", "quantity", "unit_price", "discount"],
    "allowed_categories": ["Electronics", "Home"],
    "allowed_regions": ["North", "South"],
    "max_discount": 0.9,
}


def row(**over):
    base = {"order_id": "A1", "order_date": "2024-10-01", "region": "North", "product": "Lamp",
            "category": "Home", "quantity": "2", "unit_price": "10", "discount": "0.1"}
    base.update(over)
    return base


def run(*rows):
    return validate(pd.DataFrame(list(rows)).astype(str).replace("None", None), RULES)


def test_good_row_passes_and_revenue_is_calculated():
    r = run(row())
    assert len(r.valid) == 1 and len(r.rejected) == 0
    assert r.valid.loc[0, "revenue"] == pytest.approx(18.0)  # 2 x 10 x (1 - 0.1)


@pytest.mark.parametrize("override, reason", [
    ({"quantity": "-1"}, "quantity not a positive whole number"),
    ({"quantity": "1.5"}, "quantity not a positive whole number"),
    ({"unit_price": "0"}, "invalid unit price"),
    ({"discount": "1.5"}, "discount out of range"),
    ({"order_date": "31/12/2024"}, "invalid date"),
    ({"category": "Misc"}, "unknown category"),
    ({"region": None}, "missing value"),
])
def test_bad_rows_are_rejected_with_reason(override, reason):
    r = run(row(**override))
    assert len(r.valid) == 0
    assert r.rejected.loc[0, "reason"] == reason


def test_duplicate_order_ids_are_all_rejected():
    r = run(row(order_id="X"), row(order_id="X"), row(order_id="Y"))
    assert list(r.valid.order_id) == ["Y"]
    assert set(r.rejected.reason) == {"duplicate order_id in file"}


def test_missing_column_rejects_whole_file():
    df = pd.DataFrame([row()]).drop(columns=["discount"])
    with pytest.raises(SchemaError):
        validate(df, RULES)
