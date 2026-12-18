import json
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Generator

import google.generativeai as genai
import httpx
import requests
from openai import OpenAI

logger = logging.getLogger(__name__)


class BaseLLM(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Generate a complete response synchronously."""
        pass

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        """Yield response chunks synchronously by default."""
        yield self.generate(prompt)

    @abstractmethod
    async def agenerate_stream(
        self,
        prompt: str,
        llm_options: dict | None = None,
    ) -> AsyncGenerator[str, None]:
        """Yield response chunks asynchronously."""
        if False:
            yield ""


class OllamaLLM(BaseLLM):
    def __init__(self, config: dict):
        # Generic base_url with fallback to ollama_url for compatibility
        self.base_url = (
            config.get("base_url")
            or config.get("ollama_url")
            or "http://localhost:11434"
        ).rstrip("/")
        self.model = config.get("model_name", "llama3.1")

    def generate(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_predict": 300, "temperature": 0.7},
        }
        try:
            resp = requests.post(
                f"{self.base_url}/api/generate", json=payload, timeout=120
            )
            resp.raise_for_status()
            return resp.json().get("response", "")
        except Exception as e:
            logger.error("Ollama error: %s", e, exc_info=True)
            return "Error contacting Ollama."

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": True,
            "options": {"num_predict": 300, "temperature": 0.7},
        }
        try:
            logger.info(
                "Starting sync Ollama stream to %s (model=%s)",
                self.base_url,
                self.model,
            )
            with requests.post(
                f"{self.base_url}/api/generate", json=payload, stream=True, timeout=(10, 30)
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    data = json.loads(line)
                    chunk = data.get("response", "")
                    if chunk:
                        yield chunk
                    if data.get("done"):
                        break
        except Exception as e:
            logger.error("Ollama sync stream error: %s", e, exc_info=True)
            yield "Error contacting Ollama."

    async def agenerate_stream(
        self,
        prompt: str,
        llm_options: dict | None = None,
    ) -> AsyncGenerator[str, None]:
        # Pass llm_options dictionary as-is to Ollama options
        options = llm_options if isinstance(llm_options, dict) and llm_options else None

        # Connect timeout: 10s, Read timeout: 300s to support slow generation (~1 token/sec)
        timeout = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)

        async with httpx.AsyncClient(timeout=timeout) as client:
            try:
                logger.info(
                    "Starting async Ollama stream (model=%s, options=%s) to %s",
                    self.model,
                    options,
                    self.base_url,
                )
                payload = {
                    "model": self.model,
                    "prompt": prompt,
                    "stream": True,
                }
                if options is not None:
                    payload["options"] = options

                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/generate",
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line:
                            data = json.loads(line)
                            chunk = data.get("response", "")
                            if chunk:
                                yield chunk
            except Exception as e:
                logger.error("Async Ollama stream error: %s", e, exc_info=True)
                yield "Error contacting Ollama."


class OpenAILLM(BaseLLM):
    def __init__(self, config: dict):
        # Generic base_url for OpenAI-compatible endpoints (DeepSeek, local gateways, etc.)
        kwargs = {"api_key": config.get("openai_api_key", "")}
        base_url = config.get("base_url")
        if base_url:
            kwargs["base_url"] = base_url
        self.client = OpenAI(**kwargs)
        self.model = config.get("model_name", "gpt-4o-mini")

    def generate(self, prompt: str) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.error("OpenAI/DeepSeek error: %s", e, exc_info=True)
            return "Error contacting LLM provider."

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        try:
            logger.info("Starting OpenAI stream (model=%s)", self.model)
            stream = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            logger.error("OpenAI stream error: %s", e, exc_info=True)
            yield "Error contacting LLM provider."

    async def agenerate_stream(
        self,
        prompt: str,
        llm_options: dict | None = None,
    ) -> AsyncGenerator[str, None]:
        # Fallback async stream yielding sync chunks
        for chunk in self.generate_stream(prompt):
            yield chunk


class GeminiLLM(BaseLLM):
    def __init__(self, config: dict):
        genai.configure(api_key=config.get("gemini_api_key", ""))
        self.model = genai.GenerativeModel(config.get("model_name", "gemini-2.5-flash"))

    def generate(self, prompt: str) -> str:
        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            logger.error("Gemini error: %s", e, exc_info=True)
            return "Error contacting Gemini."

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        try:
            logger.info("Starting Gemini stream (model=%s)", self.model.model_name)
            response = self.model.generate_content(prompt, stream=True)
            for chunk in response:
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            logger.error("Gemini stream error: %s", e, exc_info=True)
            yield "Error contacting Gemini."

    async def agenerate_stream(
        self,
        prompt: str,
        llm_options: dict | None = None,
    ) -> AsyncGenerator[str, None]:
        # Fallback async stream yielding sync chunks
        for chunk in self.generate_stream(prompt):
            yield chunk


def get_llm_provider(llm_config: dict) -> BaseLLM:
    """Instantiate the appropriate LLM provider from configuration."""
    provider = (llm_config or {}).get("provider", "ollama").lower()
    if provider == "openai":
        return OpenAILLM(llm_config)
    if provider == "gemini":
        return GeminiLLM(llm_config)
    return OllamaLLM(llm_config)