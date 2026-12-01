"""Conservative normalization for a single answer."""

import re

PAIRS = {"(": ")", "[": "]", '"': '"', "'": "'", "`": "`", "“": "”", "‘": "’"}


def undecorate(text, suffixes):
    text = text.strip()
    if text and text[-1] in suffixes:
        text = text[:-1].rstrip()
    if len(text) > 1 and PAIRS.get(text[0]) == text[-1]:
        text = text[1:-1].strip()
    return text


def normalized_answer(answer, question, rule, parse_number, numeric_pattern):
    kind = rule["type"]
    if kind == "numeric":
        value = parse_number(answer)
        if value is not None:
            return str(value)
        if not isinstance(answer, str):
            return None
        text = undecorate(answer, "!")
        if text.startswith("−"):
            text = "-" + text[1:]
        value = parse_number(text)
        if value is not None:
            return str(value)
        if not rule.get("units"):
            return None
        match = re.fullmatch(rf"({numeric_pattern})\s+([^\r\n]+)", text)
        if match:
            unit = " ".join(match[2].casefold().split())
            allowed = {" ".join(option.casefold().split()) for option in rule["units"]}
            if unit not in allowed and unit.endswith("."):
                unit = unit[:-1]
            if unit in allowed and (value := parse_number(match[1])) is not None:
                return str(value)
        return None
    if not isinstance(answer, str):
        return None
    if kind == "choice":
        text = answer.strip()
        choice = text[0] if re.fullmatch(r"[A-Za-z]\)", text) else undecorate(text, ".!")
        if re.fullmatch(r"[A-Za-z]", choice) and choice.upper() in question["options"]:
            return choice.upper()
        return None
    return undecorate(answer, ".!") or None
