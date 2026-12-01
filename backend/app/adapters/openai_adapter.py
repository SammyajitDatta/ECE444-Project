import json

import requests
from flask import abort


def strict_schema(contract):
    schema = contract.model_json_schema()

    def visit(node):
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object":
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)

    visit(schema)
    return schema


class OpenAIAdapter:
    def __init__(self, api_key, model):
        self.api_key = api_key
        self.model = model

    def generate(self, instructions, context, contract, document):
        if not self.api_key:
            abort(503, "Set OPENAI_API_KEY in the backend environment to use AI.")
        content = [
            {"type": "input_text", "text": json.dumps(context, ensure_ascii=False)}
        ]
        if document:
            content.append(document)
        try:
            response = requests.post(
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "store": False,
                    "instructions": instructions,
                    "input": [{"role": "user", "content": content}],
                    "text": {
                        "format": {
                            "type": "json_schema",
                            "name": contract.__name__,
                            "strict": True,
                            "schema": strict_schema(contract),
                        }
                    },
                },
                timeout=(10, 120),
            )
            if response.status_code == 429:
                abort(429, "OpenAI rate or credit limit reached.")
            if response.status_code in (401, 403, 404):
                abort(503, "Check the configured OpenAI key, model and permissions.")
            response.raise_for_status()
            result = response.json()
        except requests.Timeout:
            abort(504, "OpenAI timed out. Try again.")
        except (requests.RequestException, ValueError):
            abort(502, "OpenAI could not process this request.")
        if result.get("status") == "completed":
            for item in result.get("output", []):
                for part in item.get("content", []):
                    if part.get("type") == "output_text":
                        return part["text"]
        abort(422, "OpenAI could not complete the requested document.")
