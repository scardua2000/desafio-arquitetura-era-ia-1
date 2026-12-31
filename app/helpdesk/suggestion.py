import asyncio
import json

from .ports import SuggestionCapability
from .schemas import TicketInput


async def suggest(ticket: TicketInput, capability: SuggestionCapability):
    queue = asyncio.Queue(maxsize=16)
    loop = asyncio.get_running_loop()
    stopped = asyncio.Event()

    def produce():
        import concurrent.futures

        def send(item):
            future = asyncio.run_coroutine_threadsafe(queue.put(item), loop)
            while True:
                try:
                    future.result(timeout=1)
                    return True
                except concurrent.futures.TimeoutError:
                    if stopped.is_set():
                        future.cancel()
                        return False

        stream = capability.suggest(ticket.text)
        try:
            for chunk in stream:
                if stopped.is_set() or not send(('chunk', chunk)):
                    return
            send(('end', None))
        except Exception:
            send(('error', None))
        finally:
            stream.close()

    producer = asyncio.create_task(asyncio.to_thread(produce))
    try:
        while True:
            try:
                kind, chunk = await asyncio.wait_for(queue.get(), timeout=5)
            except asyncio.TimeoutError:
                yield ': keepalive\n\n'
                continue
            if kind == 'chunk':
                yield f"data: {json.dumps({'chunk': chunk}, ensure_ascii=False)}\n\n"
            elif kind == 'end':
                yield f"event: end\ndata: {json.dumps({'ticket_id': ticket.ticket_id}, ensure_ascii=False)}\n\n"
                break
            else:
                yield f"event: error\ndata: {json.dumps({'ticket_id': ticket.ticket_id, 'message': 'Sugestão interrompida'}, ensure_ascii=False)}\n\n"
                break
    finally:
        stopped.set()
        if producer.done():
            await producer
