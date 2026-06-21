"""
Anomaly detection service.

Three independent rules, each appending to a row's anomaly reasons rather
than overwriting -- a single transaction can trigger more than one rule.
"""

import pandas as pd

DOMESTIC_ONLY_MERCHANTS = {"Swiggy", "Ola", "IRCTC"}
OUTLIER_MULTIPLIER = 3


def detect_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    """
    Adds `is_anomaly` (bool) and `anomaly_reason` (str) columns to a
    cleaned transactions DataFrame.
    """
    df = df.copy()
    reasons = [[] for _ in range(len(df))]

    medians = df.groupby("account_id")["amount"].median()
    for i, row in df.iterrows():
        median = medians[row["account_id"]]
        if median > 0 and row["amount"] > OUTLIER_MULTIPLIER * median:
            reasons[i].append(
                f"Amount {row['amount']:.2f} exceeds 3x account median ({median:.2f})"
            )

    for i, row in df.iterrows():
        if row["currency"] == "USD" and row["merchant"] in DOMESTIC_ONLY_MERCHANTS:
            reasons[i].append(
                f"USD transaction on domestic-only merchant '{row['merchant']}'"
            )

    for i, row in df.iterrows():
        if str(row.get("notes", "")).strip().upper() == "SUSPICIOUS":
            reasons[i].append("Flagged SUSPICIOUS in source notes")

    df["anomaly_reason"] = ["; ".join(r) if r else None for r in reasons]
    df["is_anomaly"] = df["anomaly_reason"].notna()

    return df
