from __future__ import annotations

import math
from typing import Any, Iterable

from benchmarks.common import normalize_choice, normalize_text


def exact_match(prediction: Any, reference: Any) -> float:
    return float(normalize_text(prediction) == normalize_text(reference))


def ordered_list_match(prediction: Any, reference: Any) -> float:
    if isinstance(prediction, str):
        prediction = [part.strip() for part in prediction.split(",") if part.strip()]
    if not isinstance(prediction, list) or not isinstance(reference, list):
        return 0.0
    if len(prediction) != len(reference):
        return 0.0
    return float(all(normalize_text(a) == normalize_text(b) for a, b in zip(prediction, reference)))


def set_match(prediction: Any, reference: Any) -> float:
    if isinstance(prediction, str):
        prediction = [part.strip() for part in prediction.split(",") if part.strip()]
    if not isinstance(prediction, list) or not isinstance(reference, list):
        return 0.0
    return float({normalize_text(x) for x in prediction} == {normalize_text(x) for x in reference})


def choice_match(prediction: Any, reference: Any) -> float:
    return float(normalize_choice(prediction) == normalize_choice(reference))


def answer_alias_match(prediction: Any, references: Any) -> float:
    if not isinstance(references, list):
        references = [references]
    p = normalize_text(prediction)
    return float(any(p == normalize_text(r) for r in references))


def recall_at_k(retrieved_ids: Iterable[str], gold_ids: Iterable[str], k: int = 30) -> float | None:
    gold = {str(x) for x in gold_ids if x is not None}
    if not gold:
        return None
    retrieved = [str(x) for x in retrieved_ids][:k]
    return len(gold.intersection(retrieved)) / len(gold)


def ndcg_at_k(retrieved_ids: Iterable[str], gold_ids: Iterable[str], k: int = 30) -> float | None:
    gold = {str(x) for x in gold_ids if x is not None}
    if not gold:
        return None
    retrieved = [str(x) for x in retrieved_ids][:k]
    dcg = 0.0
    seen: set[str] = set()
    for rank, item in enumerate(retrieved, 1):
        if item in gold and item not in seen:
            dcg += 1.0 / math.log2(rank + 1)
            seen.add(item)
    ideal_hits = min(len(gold), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else None


def aggregate(values: Iterable[float | None]) -> float | None:
    clean = [v for v in values if v is not None]
    return sum(clean) / len(clean) if clean else None
