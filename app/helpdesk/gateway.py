from openai import OpenAI

from .ports import (ClassificationCapability, ExtractionCapability,
                    SuggestionCapability, TopicsCapability)


class Gateway(ClassificationCapability, ExtractionCapability, SuggestionCapability, TopicsCapability):
    def __init__(self, base_url: str, api_key: str, max_output_tokens: int):
        self.client = OpenAI(base_url=base_url, api_key=api_key, max_retries=2)
        self.max_output_tokens = max_output_tokens

    def _complete(self, model: str, task: str, text: str, max_tokens: int | None = None) -> str:
        options = {"max_tokens": max_tokens} if max_tokens is not None else {}
        response = self.client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": f"TASK: {task}\n{text}"}],
            **options,
        )
        return response.choices[0].message.content

    def classify(self, text: str) -> str:
        return self._complete("classification", "classify", text)

    def extract(self, text: str) -> str:
        return self._complete("extraction", "extract", text)

    def suggest(self, text: str) -> str:
        return self._complete("suggestion", "suggest", text, self.max_output_tokens)

    def topics(self, text: str) -> str:
        return self._complete("topics", "topics", text, self.max_output_tokens)
