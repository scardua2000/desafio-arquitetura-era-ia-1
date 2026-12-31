from openai import OpenAI


class Gateway:
    def __init__(self, base_url: str, api_key: str):
        self.client = OpenAI(base_url=base_url, api_key=api_key, max_retries=2)

    def classify(self, text: str) -> str:
        response = self.client.chat.completions.create(
            model="classification",
            messages=[{"role": "user", "content": f"TASK: classify\n{text}"}],
        )
        return response.choices[0].message.content
