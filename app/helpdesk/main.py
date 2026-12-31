import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from . import classification, extraction, suggestion
from .gateway import Gateway
from .jobs import ReportJobs
from .schemas import Classification, OrderData, PeriodInput, TicketInput
from .ticket_file import JsonlTicketSource

app = FastAPI(title="Helpdesk")
capability = Gateway(base_url=os.environ["GATEWAY_BASE_URL"],
                     api_key=os.environ["GATEWAY_API_KEY"], max_output_tokens=2000)
ticket_source = JsonlTicketSource(path="/data/tickets.jsonl")
tickets_per_call = 150
jobs = ReportJobs(capability, ticket_source, tickets_per_call)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, capability)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput):
    return StreamingResponse(suggestion.suggest(ticket, capability), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, capability)


@app.post("/reports/topics")
def topics_report(period: PeriodInput):
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")
    job_id = jobs.submit(period)
    return JSONResponse({"id": job_id, "state": "pending"}, status_code=202,
                        headers={"Location": f"/reports/topics/{job_id}", "Retry-After": "1"})


@app.get("/reports/topics/{job_id}")
def report_status(job_id: str):
    item = jobs.get(job_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Relatório não encontrado")
    if item["state"] == "done":
        return RedirectResponse(f"/reports/topics/{job_id}/result", status_code=303)
    return item


@app.get("/reports/topics/{job_id}/result")
def report_result(job_id: str):
    item = jobs.get(job_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Relatório não encontrado")
    if item["state"] != "done":
        raise HTTPException(status_code=409, detail="Relatório ainda não concluído")
    return item["result"]
