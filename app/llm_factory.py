import logging
from abc import ABC, abstractmethod
import requests
from openai import OpenAI
import google.generativeai as genai

logger = logging.getLogger(__name__)


class BaseLLM(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str:
        pass


class OllamaLLM(BaseLLM):
    def __init__(self, config: dict):
        self.url = config.get("ollama_url", "http://localhost:11434").rstrip("/")
        self.model = config.get("model_name", "llama3.1")

    def generate(self, prompt: str) -> str:
        payload = {"model": self.model, "prompt": prompt, "stream": False}
        try:
            resp = requests.post(f"{self.url}/api/generate", json=payload, timeout=120)
            resp.raise_for_status()
            return resp.json().get("response", "")
        except Exception as e:
            logger.error(f"Ollama error: {e}")
            return "Error contacting Ollama."


class OpenAILLM(BaseLLM):
    def __init__(self, config: dict):
        self.client = OpenAI(api_key=config.get("openai_api_key", ""))
        self.model = config.get("model_name", "gpt-4o-mini")

    def generate(self, prompt: str) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"OpenAI error: {e}")
            return "Error contacting OpenAI."


class GeminiLLM(BaseLLM):
    def __init__(self, config: dict):
        genai.configure(api_key=config.get("gemini_api_key", ""))
        self.model = genai.GenerativeModel(config.get("model_name", "gemini-pro"))

    def generate(self, prompt: str) -> str:
        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            logger.error(f"Gemini error: {e}")
            return "Error contacting Gemini."


def get_llm_provider(llm_config: dict) -> BaseLLM:
    """Factory pattern to instantiate the correct LLM based on JSON config."""
    provider = llm_config.get("provider", "ollama").lower()
    if provider == "openai":
        return OpenAILLM(llm_config)
    elif provider == "gemini":
        return GeminiLLM(llm_config)
    else:
        return OllamaLLM(llm_config)