import ast
import asyncio
import json
import logging
import os

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .nodify_client import NodifyClient
from .llm_factory import get_llm_provider
from .workflow_engine import WorkflowEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Nodify AI Chatbot")
templates = Jinja2Templates(directory="app/templates")

nodify_assets: dict = {}
_assets_lock = asyncio.Lock()
RELOAD_INTERVAL_SECONDS = int(os.getenv("NODIFY_RELOAD_INTERVAL", "60"))

DEFAULT_UI_TEXTS = {
    "welcome_message": "Hello! How can I help you today?",
    "input_placeholder": "Type your message...",
    "send_button": "Send",
    "loading_text": "Thinking...",
    "error_text": "Error connecting to server.",
    "bot_default_name": "AI Assistant",
    "no_response_text": "No response generated.",
    "workflow_not_loaded_text": "Workflow not loaded from Nodify.",
    "step_messages": {
        "summarize_history": "Summarizing conversation history...",
        "analyze": "Analyzing your message...",
        "respond": "Drafting a response...",
        "update_history": "Updating local history...",
    },
}


def _get_ui_texts(workflow: dict | None) -> dict:
    conf_ui = (workflow or {}).get("ui_texts", {})
    merged = {**DEFAULT_UI_TEXTS, **conf_ui}
    merged["step_messages"] = {
        **DEFAULT_UI_TEXTS["step_messages"],
        **(conf_ui.get("step_messages") or {}),
    }
    return merged


def _parse_context_items(raw_content: str | None) -> list[str]:
    if not raw_content or not raw_content.strip():
        return []

    text = raw_content.strip()
    parsed = None

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        try:
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError) as exc:
            logger.error(f"Failed to parse LLM context content: {exc}")
            return [text]

    if isinstance(parsed, list):
        return [str(item).strip() for item in parsed if item is not None and str(item).strip()]
    if isinstance(parsed, dict):
        items = parsed.get("items") or parsed.get("context") or parsed.get("data")
        if isinstance(items, list):
            return [str(item).strip() for item in items if item is not None and str(item).strip()]
    if isinstance(parsed, str) and parsed.strip():
        return [parsed.strip()]

    return []


def _load_assets_from_workflow(client: NodifyClient, workflow: dict | None) -> dict:
    assets_conf = (workflow or {}).get("assets", {})
    css_code = assets_conf.get("css_code") or os.getenv("NODIFY_CSS_CODE", "")
    js_code = assets_conf.get("js_code") or os.getenv("NODIFY_JS_CODE", "")
    avatar_code = assets_conf.get("avatar_code") or os.getenv("NODIFY_AVATAR_CODE", "")
    llm_context_code = (
        assets_conf.get("llm_context_code")
        or (workflow or {}).get("llm_context_code")
        or os.getenv("NODIFY_LLM_CONTEXT_CODE", "")
    )

    raw_context = client.fetch_content(llm_context_code) if llm_context_code else None
    context_items = _parse_context_items(raw_context)

    return {
        "css": client.get_asset(css_code, is_file=False),
        "js": client.get_asset(js_code, is_file=False),
        "avatar": client.get_asset(avatar_code, is_file=True),
        "llm_context_items": context_items,
    }


async def refresh_nodify_assets() -> None:
    """(Re)charge workflow + assets depuis Nodify. Sûr à appeler en boucle."""
    async with _assets_lock:
        logger.info("Refreshing assets from Nodify CMS...")
        client = NodifyClient()

        # fetch bloquant -> thread
        workflow = await asyncio.to_thread(client.get_workflow)

        if workflow:
            resolved = await asyncio.to_thread(_load_assets_from_workflow, client, workflow)
            # remplacement atomique
            nodify_assets.clear()
            nodify_assets["workflow"] = workflow
            nodify_assets.update(resolved)
            logger.info(
                f"Workflow '{workflow.get('name')}' loaded, "
                f"{len(nodify_assets.get('llm_context_items', []))} context items."
            )
        else:
            logger.error("Failed to load workflow from Nodify! Keeping previous assets if any.")
            # On ne vide PAS les assets existants : on garde la dernière version valide
            nodify_assets.setdefault("css", "")
            nodify_assets.setdefault("js", "")
            nodify_assets.setdefault("avatar", "")
            nodify_assets.setdefault("llm_context_items", [])


async def _periodic_reload():
    while True:
        await asyncio.sleep(RELOAD_INTERVAL_SECONDS)
        try:
            await refresh_nodify_assets()
        except Exception as exc:
            logger.error(f"Periodic Nodify reload failed: {exc}")


@app.on_event("startup")
async def on_startup():
    await refresh_nodify_assets()
    asyncio.create_task(_periodic_reload())


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = Field(default_factory=list)


@app.get("/", response_class=HTMLResponse)
async def chat_ui(request: Request):
    workflow = nodify_assets.get("workflow") or {}
    ui_texts = _get_ui_texts(workflow)
    bot_name = ui_texts.get("bot_default_name") or workflow.get("name", DEFAULT_UI_TEXTS["bot_default_name"])

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "bot_name": bot_name,
            "custom_css": nodify_assets.get("css", ""),
            "custom_js": nodify_assets.get("js", ""),
            "bot_avatar": nodify_assets.get("avatar", ""),
            "ui_texts": ui_texts,
        },
    )


@app.post("/chat")
async def chat_endpoint(req: ChatRequest):
    workflow = nodify_assets.get("workflow")
    ui_texts = _get_ui_texts(workflow)

    if not workflow:
        return {"error": ui_texts["workflow_not_loaded_text"]}

    llm_config = workflow.get("llm_config", {})
    llm = get_llm_provider(llm_config)
    context_items = nodify_assets.get("llm_context_items", [])

    engine = WorkflowEngine(
        workflow,
        llm,
        step_messages=ui_texts["step_messages"],
        context_items=context_items,
    )
    final_state = engine.run(req.message, history=req.history)

    return {
        "reply": final_state.get("reply") or ui_texts["no_response_text"],
        "history": final_state.get("history", req.history),
    }


@app.post("/chat/stream")
async def chat_stream_endpoint(req: ChatRequest):
    workflow = nodify_assets.get("workflow")
    ui_texts = _get_ui_texts(workflow)

    def event_generator():
        if not workflow:
            yield json.dumps({"type": "error", "error": ui_texts["workflow_not_loaded_text"]}) + "\n"
            return

        llm_config = workflow.get("llm_config", {})
        llm = get_llm_provider(llm_config)
        context_items = nodify_assets.get("llm_context_items", [])
        engine = WorkflowEngine(
            workflow,
            llm,
            step_messages=ui_texts["step_messages"],
            context_items=context_items,
        )

        try:
            for event in engine.iter_steps(req.message, history=req.history):
                if event["type"] == "step":
                    yield json.dumps({
                        "type": "step",
                        "step": event["step"],
                        "message": event["message"],
                    }) + "\n"
                elif event["type"] == "done":
                    state = event["state"]
                    yield json.dumps({
                        "type": "done",
                        "reply": state.get("reply") or ui_texts["no_response_text"],
                        "history": state.get("history", req.history),
                    }) + "\n"
        except Exception as exc:
            logger.error(f"Stream workflow error: {exc}")
            yield json.dumps({"type": "error", "error": ui_texts["error_text"]}) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")