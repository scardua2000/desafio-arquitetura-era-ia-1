import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import report
from .ports import TopicsCapability
from .schemas import PeriodInput
from .tickets import TicketSource


class ReportJobs:
    def __init__(self, capability: TopicsCapability, source: TicketSource, batch_size: int):
        self.capability = capability
        self.source = source
        self.batch_size = batch_size
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.lock = threading.Lock()
        self.items = {}

    def submit(self, period: PeriodInput) -> str:
        job_id = uuid.uuid4().hex
        with self.lock:
            self.items[job_id] = {"state": "pending"}
        self.pool.submit(self._run, job_id, period)
        return job_id

    def get(self, job_id: str):
        with self.lock:
            item = self.items.get(job_id)
            return dict(item) if item else None

    def _update(self, job_id, **values):
        with self.lock:
            self.items[job_id].update(values)

    def _run(self, job_id, period):
        self._update(job_id, state="running", progress={"processed": 0, "total": None})
        try:
            def progress(processed, total):
                self._update(job_id, progress={"processed": processed, "total": total})
            result = report.topics(period, self.capability, self.source, self.batch_size, progress)
            self._update(job_id, state="done", result=result.model_dump(mode="json"))
        except Exception as error:
            self._update(job_id, state="failed", reason=getattr(error, "detail", "Falha ao processar relatório"))
