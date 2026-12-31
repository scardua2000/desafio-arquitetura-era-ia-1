import os

from fastapi import FastAPI

from . import classification, extraction, report, suggestion
from .gateway import Gateway
from .schemas import (Classification, OrderData, PeriodInput, ReplySuggestion, TicketInput,
                      TopicsReport)
from .ticket_file import JsonlTicketSource

app = FastAPI(title="Helpdesk")
capability = Gateway(base_url=os.environ["GATEWAY_BASE_URL"],
                     api_key=os.environ["GATEWAY_API_KEY"], max_output_tokens=2000)
ticket_source = JsonlTicketSource(path="/data/tickets.jsonl")
tickets_per_call = 150


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, capability)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput) -> ReplySuggestion:
    return suggestion.suggest(ticket, capability)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, capability)


@app.post("/reports/topics")
def topics_report(period: PeriodInput) -> TopicsReport:
    return report.topics(period, capability, ticket_source, tickets_per_call)
