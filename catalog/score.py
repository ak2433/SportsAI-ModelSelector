"""Helpers for catalog metadata.

Model scoring (depth/width priors) is not applied at fetch or store time.
"""


def parse_params_billions(value: str | None) -> float | None:
    if not value:
        return None

    text = str(value).strip().upper()
    try:
        if text.endswith("B"):
            return float(text[:-1])
        if text.endswith("M"):
            return float(text[:-1]) / 1000
        return float(text) / 1_000_000_000
    except ValueError:
        return None
