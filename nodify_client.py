import os
import json
import logging
import requests

logger = logging.getLogger(__name__)

class NodifyClient:
    """Client to fetch workflow and assets from Nodify Headless CMS."""
    def __init__(self):
        self.base_url = os.getenv("NODIFY_API_URL", "http://localhost:1080").rstrip("/")
        self.status = os.getenv("NODIFY_STATUS", "").strip()

    def fetch_content(self, code: str) -> str | None:
        """Fetches raw text content (JSON, CSS, JS) by its code from Nodify."""
        if not code:
            return None
        url = f"{self.base_url}/contents-node/code/{code}?payloadOnly=true"
        if self.status:
            url += f"&status={self.status}"
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            return response.text
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch content {code}: {e}")
            return None

    def get_workflow(self) -> dict | None:
        """Fetches and parses the main workflow JSON."""
        # CORRECTION ICI : Utiliser CHATBOT_CONF_CODE
        code = os.getenv("CHATBOT_CONF_CODE")
        raw = self.fetch_content(code)
        if raw:
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                logger.error("Failed to parse workflow JSON")
                return None
        return None

    def get_asset(self, code: str, is_file: bool = False) -> str:
        """Fetches CSS/JS text or returns file URL."""
        if not code:
            return ""
        if is_file:
            return f"{self.base_url}/contents-node/code/{code}/file"
        return self.fetch_content(code) or ""