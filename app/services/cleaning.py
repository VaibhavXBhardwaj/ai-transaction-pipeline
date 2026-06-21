"""
Data cleaning service.

Pure functions, no DB/Celery/FastAPI imports here -- this module takes a
pandas DataFrame in and returns a cleaned one out, so it's trivially
testable in isolation and reusable from both the worker task and any
future script/test.
"""

import re
from datetime import datetime

import pandas as pd

EXPECTED_COLUMNS = [
    "txn_id", "date", "merchant", "amount", "currency",
    "status", "category", "account_id", "notes",
]

_DATE_FORMATS = [
    ("%d-%m-%Y", re.compile(r"^\d{2}-\d{2}-\d{4}$")),
    ("%Y/%m/%d", re.compile(r"^\d{4}/\d{2}/\d{2}$")),
    ("%Y-%m-%d", re.compile(r"^\d{4}-\d{2}-\d{2}$")),
]


def parse_date(raw: str) -> str:
    """
    Normalize a date string in any of the known formats to ISO 8601
    (YYYY-MM-DD). Raises ValueError if the format isn't recognized --
    callers should catch this per-row rather than let one bad date kill
    the whole batch.
    """
    raw = raw.strip()
    for fmt, pattern in _DATE_FORMATS:
        if pattern.match(raw):
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
    raise ValueError(f"Unrecognized date format: {raw!r}")


def parse_amount(raw) -> float:
    """Strip a leading '$' (or any non-numeric prefix) and cast to float."""
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = re.sub(r"[^0-9.\-]", "", str(raw))
    return float(cleaned)


def validate_columns(df: pd.DataFrame) -> list[str]:
    """Returns a list of missing expected columns (empty list = valid)."""
    return [col for col in EXPECTED_COLUMNS if col not in df.columns]


def clean_transactions(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Applies all cleaning rules from the spec and returns (cleaned_df, stats).
    """
    stats = {"row_count_raw": len(df)}

    df = df.copy()

    parsed_dates = []
    bad_date_rows = []
    for idx, raw in df["date"].items():
        try:
            parsed_dates.append(parse_date(str(raw)))
        except ValueError:
            parsed_dates.append(None)
            bad_date_rows.append(idx)
    df["date"] = parsed_dates
    if bad_date_rows:
        df = df.drop(index=bad_date_rows)
    stats["rows_dropped_bad_date"] = len(bad_date_rows)

    df["amount"] = df["amount"].apply(parse_amount)
    df["status"] = df["status"].astype(str).str.upper().str.strip()
    df["currency"] = df["currency"].astype(str).str.upper().str.strip()

    df["category"] = df["category"].fillna("").astype(str).str.strip()
    blank_category_mask = df["category"] == ""
    stats["rows_blank_category"] = int(blank_category_mask.sum())
    df.loc[blank_category_mask, "category"] = "Uncategorised"

    df["merchant"] = df["merchant"].astype(str).str.strip()
    df["account_id"] = df["account_id"].astype(str).str.strip()
    df["notes"] = df["notes"].fillna("").astype(str).str.strip()
    df["txn_id"] = df["txn_id"].apply(lambda x: str(x).strip() if pd.notna(x) and str(x).strip() else None)

    before = len(df)
    df = df.drop_duplicates(subset=EXPECTED_COLUMNS, keep="first")
    stats["rows_dropped_duplicate"] = before - len(df)

    stats["row_count_clean"] = len(df)
    return df.reset_index(drop=True), stats
