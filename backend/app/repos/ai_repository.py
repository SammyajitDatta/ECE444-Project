import os

from app.adapters.openai_adapter import OpenAIAdapter


def create_ai_repository():
    provider = os.getenv("AI_PROVIDER", "openai").strip().lower()
    if provider != "openai":
        raise ValueError(f"Unsupported AI_PROVIDER: {provider}")
    return OpenAIAdapter(
        os.getenv("OPENAI_API_KEY"), os.getenv("AI_MODEL", "gpt-6-luna")
    )
