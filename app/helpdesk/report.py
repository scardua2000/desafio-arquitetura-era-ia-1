import json

from fastapi import HTTPException

from .ports import TopicsCapability
from .schemas import PeriodInput, Topic, TopicsReport
from .tickets import TicketSource


def topics(period: PeriodInput, capability: TopicsCapability, source: TicketSource, batch_size: int, progress=None) -> TopicsReport:
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")

    selected = source.in_period(period.start, period.end)
    if progress:
        progress(0, len(selected))

    # O mês inteiro não cabe numa chamada: processa em lotes, um depois do outro.
    totals: dict[str, dict] = {}
    for first in range(0, len(selected), batch_size):
        batch = selected[first:first + batch_size]
        content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
        answer = json.loads(capability.topics(content))
        for item in answer["topics"]:
            current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
            current["count"] += item["count"]
            current["examples"] = (current["examples"] + item["examples"])[:3]
        if progress:
            progress(min(first + len(batch), len(selected)), len(selected))

    items = [Topic(topic=name, **data) for name, data in totals.items()]
    items.sort(key=lambda t: (-t.count, t.topic))
    return TopicsReport(start=period.start, end=period.end, total_tickets=len(selected), topics=items)
