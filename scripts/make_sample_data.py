"""
Create 8 weekly SYNTHETIC order-export files in data/incoming/, the way a shop system or ERP
would drop them - including realistic problems for the validator to catch:
missing values, negative quantities, unknown categories, bad dates, duplicate order IDs,
and one file delivered twice under a different name.
"""
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INCOMING = ROOT / "data" / "incoming"
INCOMING.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(3)

PRODUCTS = {
    "Electronics": [("Wireless Earbuds", 59), ("Smart Watch", 149), ("Power Bank", 35), ("Bluetooth Speaker", 79)],
    "Home": [("Desk Lamp", 39), ("Coffee Maker", 89), ("Throw Blanket", 45)],
    "Clothing": [("Running Jacket", 95), ("Cotton T-Shirt", 22), ("Denim Jeans", 65)],
    "Beauty": [("Face Serum", 32), ("Hair Dryer", 75)],
    "Sports": [("Yoga Mat", 28), ("Dumbbell Set", 110), ("Water Bottle", 18)],
}
order_no = 700000
week_starts = pd.date_range("2024-09-02", periods=8, freq="W-MON")
for wi, ws in enumerate(week_starts):
    n = int(rng.integers(420, 560) * (1 + 0.03 * wi))
    rows = []
    for _ in range(n):
        order_no += 1
        cat = rng.choice(list(PRODUCTS))
        prod, price = PRODUCTS[cat][rng.integers(len(PRODUCTS[cat]))]
        rows.append({
            "order_id": f"ORD{order_no}",
            "order_date": (ws + pd.Timedelta(days=int(rng.integers(0, 7)))).strftime("%Y-%m-%d"),
            "region": rng.choice(["North", "South", "East", "West"], p=[.3, .25, .2, .25]),
            "product": prod, "category": cat,
            "quantity": int(rng.choice([1, 1, 1, 2, 2, 3, 4])),
            "unit_price": price,
            "discount": float(rng.choice([0, 0, 0, .05, .1, .15, .2])),
        })
    df = pd.DataFrame(rows)
    # ---- inject data-quality problems (~2-3% of rows) ----
    bad = rng.choice(len(df), int(len(df) * .025), replace=False)
    for j, i in enumerate(bad):
        kind = j % 6
        if kind == 0: df.loc[i, "quantity"] = -df.loc[i, "quantity"]
        elif kind == 1: df.loc[i, "category"] = "Misc"
        elif kind == 2: df.loc[i, "order_date"] = "not a date"
        elif kind == 3: df.loc[i, "region"] = None
        elif kind == 4: df.loc[i, "discount"] = 1.5
        else: df.loc[i, "order_id"] = df.loc[(i + 1) % len(df), "order_id"]  # duplicate id
    fname = INCOMING / f"orders_{ws:%Y}-W{ws.isocalendar().week:02d}.csv"
    df.to_csv(fname, index=False)
    print(f"wrote {fname.name}: {len(df)} rows")

# the ERP re-sends week 1 under a new name - the pipeline must not double count it
first = sorted(INCOMING.glob("orders_*.csv"))[0]
shutil.copy(first, INCOMING / f"RESEND_{first.name}")
print(f"wrote RESEND_{first.name} (duplicate delivery)")
