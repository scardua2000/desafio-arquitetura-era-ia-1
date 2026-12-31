import time

from fastapi import HTTPException
from openai import APIConnectionError, APITimeoutError, InternalServerError, OpenAI

from .ports import (ClassificationCapability, ExtractionCapability,
                    SuggestionCapability, TopicsCapability)


class Gateway(ClassificationCapability, ExtractionCapability, SuggestionCapability, TopicsCapability):
    def __init__(self, base_url: str, api_key: str, max_output_tokens: int):
        self.client = OpenAI(base_url=base_url, api_key=api_key, max_retries=0)
        self.max_output_tokens = max_output_tokens

    def _complete(self, model: str, task: str, text: str, max_tokens: int | None = None) -> str:
        options = {"max_tokens": max_tokens} if max_tokens is not None else {}
        destinations = [model, f"{model}-alternate"]
        if model != "extraction":
            destinations.append(f"{model}-weak")
        timeout = 3.0 if model in ("classification", "extraction") else 20.0
        for destination in destinations:
            for attempt in range(2):
                try:
                    response = self.client.chat.completions.create(
                        model=destination,
                        messages=[{"role": "user", "content": f"TASK: {task}\n{text}"}],
                        timeout=timeout,
                        **options,
                    )
                    return response.choices[0].message.content
                except (APITimeoutError, APIConnectionError, InternalServerError):
                    if attempt == 0:
                        time.sleep(0.2)
        raise HTTPException(status_code=503, detail="Capacidade de IA indisponível")

    def classify(self, text: str) -> str:
        return self._complete("classification", "classify", text)

    def extract(self, text: str) -> str:
        return self._complete("extraction", "extract", text)

    def suggest(self, text: str):
        for destination in ("suggestion", "suggestion-alternate", "suggestion-weak"):
            for attempt in range(2):
                emitted = False
                try:
                    with self.client.chat.completions.create(
                        model=destination,
                        messages=[{"role": "user", "content": f"TASK: suggest\n{text}"}],
                        max_tokens=self.max_output_tokens,
                        timeout=20.0,
                        stream=True,
                    ) as stream:
                        finished = False
                        for event in stream:
                            for choice in event.choices:
                                if choice.delta.content:
                                    emitted = True
                                    yield choice.delta.content
                                if choice.finish_reason == "stop":
                                    finished = True
                                elif choice.finish_reason is not None:
                                    raise RuntimeError("Resposta interrompida ou truncada")
                        if not finished:
                            raise RuntimeError("Resposta encerrada sem conclusão")
                        return
                except (APITimeoutError, APIConnectionError, InternalServerError, RuntimeError):
                    if emitted:
                        raise
                    if attempt == 0:
                        time.sleep(0.2)
        raise HTTPException(status_code=503, detail="Capacidade de IA indisponível")

    def topics(self, text: str) -> str:
        return self._complete("topics", "topics", text, self.max_output_tokens)
