"""
LLM service: batched category classification + narrative summary.

Both functions make exactly ONE call to Gemini regardless of how many
transactions are involved. response_mime_type="application/json" plus a
response_schema constrains Gemini to return valid, parseable JSON.

Retry logic (3 attempts, exponential backoff) is applied via tenacity.
"""

import json
import logging

from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import settings

logger = logging.getLogger(__name__)

ALLOWED_CATEGORIES = [
    "Food", "Shopping", "Travel", "Transport",
    "Utilities", "Cash Withdrawal", "Entertainment", "Other",
]

_client = genai.Client(api_key=settings.GEMINI_API_KEY)


class LLMCallError(Exception):
    """Raised when a Gemini call fails after all retries are exhausted."""
    pass


def _retryable():
    return retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )


@_retryable()
def _call_gemini(prompt: str, response_schema: dict) -> dict:
    response = _client.models.generate_content(
        model=settings.GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.1,
        ),
    )
    return json.loads(response.text)


def classify_transactions_batch(transactions: list[dict]) -> dict[str, str]:
    """
    transactions: list of dicts with row_ref, merchant, amount, currency, notes.
    Returns {row_ref: category}. Raises LLMCallError if all retries fail.
    """
    if not transactions:
        return {}

    items_text = "\n".join(
        f"- row_ref={t['row_ref']}, merchant={t['merchant']}, amount={t['amount']}, "
        f"currency={t['currency']}, notes={t['notes'] or 'none'}"
        for t in transactions
    )

    prompt = f"""You are classifying financial transactions into spending categories.

Allowed categories (use EXACTLY one of these strings, nothing else):
{", ".join(ALLOWED_CATEGORIES)}

Classify each of the following transactions. Respond with a JSON array where
each item has "row_ref" (copied exactly as given) and "category" (one of the
allowed categories above).

Transactions:
{items_text}
"""

    schema = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "row_ref": {"type": "string"},
                "category": {"type": "string", "enum": ALLOWED_CATEGORIES},
            },
            "required": ["row_ref", "category"],
        },
    }

    try:
        result = _call_gemini(prompt, schema)
    except Exception as exc:
        logger.error(f"Gemini classification batch failed after retries: {exc}")
        raise LLMCallError(str(exc)) from exc

    return {item["row_ref"]: item["category"] for item in result}


def generate_narrative_summary(
    total_spend_inr: float,
    total_spend_usd: float,
    top_merchants: list[tuple[str, float]],
    anomaly_count: int,
    total_transactions: int,
) -> dict:
    """
    One call to Gemini producing {"narrative": str, "risk_level": str}.
    Raises LLMCallError if all retries fail.
    """
    merchants_text = ", ".join(f"{name} (Rs.{amt:,.2f})" for name, amt in top_merchants)

    prompt = f"""You are summarizing a batch of financial transactions for a spending report.

Data:
- Total spend in INR: {total_spend_inr:,.2f}
- Total spend in USD: {total_spend_usd:,.2f}
- Top merchants by spend: {merchants_text}
- Number of anomalous/flagged transactions: {anomaly_count}
- Total transactions processed: {total_transactions}

Write a 2-3 sentence narrative summarizing the spending pattern, and assign
a risk_level of "low", "medium", or "high" based on the proportion and
severity of anomalies relative to total transactions.

Respond with a JSON object with exactly these fields: "narrative" (string)
and "risk_level" (one of "low", "medium", "high").
"""

    schema = {
        "type": "object",
        "properties": {
            "narrative": {"type": "string"},
            "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
        },
        "required": ["narrative", "risk_level"],
    }

    try:
        result = _call_gemini(prompt, schema)
    except Exception as exc:
        logger.error(f"Gemini narrative summary failed after retries: {exc}")
        raise LLMCallError(str(exc)) from exc

    return result
