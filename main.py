import ast
import json
import logging
import os
import threading
from flask import Flask, request, jsonify, render_template, Response
from dotenv import load_dotenv

load_dotenv()

from llm_factory import get_llm_provider
from nodify_client import NodifyClient
from workflow_engine import WorkflowEngine

# Logging Configuration
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Initialize Flask App
app = Flask(__name__, template_folder='templates')


@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Api-Key'
    return response


# Global state for Nodify assets
nodify_assets = {}
_assets_lock = threading.Lock()

# Webhook Security Variables
APP_NAME = os.getenv("APP_NAME", "")
API_KEY = os.getenv("API_KEY", "")

DEFAULT_UI_TEXTS = {
    "welcome_message": "Hello! How can I help you today?",
    "input_placeholder": "Type your message...",
    "send_button": "Send",
    "loading_text": "Thinking...",
    "error_text": "Error connecting to server.",
    "bot_default_name": "AI Assistant",
    "no_response_text": "No response generated.",
    "workflow_not_loaded_text": "Workflow not loaded from Nodify.",
    "clear_confirm_text": "Delete the entire conversation history?",
    "step_messages": {
        "summarize_history": "Summarizing conversation history...",
        "analyze": "Analyzing your message...",
        "respond": "Drafting a response...",
        "update_history": "Updating local history...",
    },
}

def _get_ui_texts(workflow):
    conf_ui = (workflow or {}).get("ui_texts", {})
    merged = {**DEFAULT_UI_TEXTS, **conf_ui}
    merged["step_messages"] = {
        **DEFAULT_UI_TEXTS["step_messages"],
        **(conf_ui.get("step_messages") or {}),
    }
    return merged

def _get_enable_clear_history(workflow):
    wf = workflow or {}
    llm_conf = wf.get("llm_config") or {}
    ui_conf = wf.get("ui_texts") or {}
    if "enable_clear_history" in llm_conf:
        return bool(llm_conf.get("enable_clear_history"))
    if "enable_clear_history" in ui_conf:
        return bool(ui_conf.get("enable_clear_history"))
    return False

def _parse_context_items(raw_content):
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
            logger.error("Failed to parse LLM context content: %s", exc)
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

def _resolve_step_contexts(client, workflow):
    step_contexts = {}
    for step in workflow.get("steps", []) or []:
        step_name = step.get("name", "unnamed_step")
        code = step.get("context_code") or ""
        if not code:
            continue
        raw = client.fetch_content(code)
        items = _parse_context_items(raw)
        step_contexts[step_name] = items
        logger.info("  step '%s' context_code=%s -> %d items", step_name, code, len(items))
    return step_contexts

def _load_assets_from_workflow(client, workflow):
    assets_conf = (workflow or {}).get("assets", {})
    css_code = assets_conf.get("css_code") or os.getenv("NODIFY_CSS_CODE", "")
    js_code = assets_conf.get("js_code") or os.getenv("NODIFY_JS_CODE", "")
    avatar_code = assets_conf.get("avatar_code") or os.getenv("NODIFY_AVATAR_CODE", "")
    avatar_user_code = assets_conf.get("avatar_user_code") or os.getenv("NODIFY_AVATAR_USER_CODE", "")
    llm_context_code = (
        assets_conf.get("llm_context_code")
        or (workflow or {}).get("llm_context_code")
        or os.getenv("NODIFY_LLM_CONTEXT_CODE", "")
    )
    raw_context = client.fetch_content(llm_context_code) if llm_context_code else None
    context_items = _parse_context_items(raw_context)
    step_contexts = _resolve_step_contexts(client, workflow or {})
    return {
        "css": client.get_asset(css_code, is_file=False),
        "js": client.get_asset(js_code, is_file=False),
        "avatar": client.get_asset(avatar_code, is_file=True),
        "avatar_user": client.get_asset(avatar_user_code, is_file=True),
        "llm_context_items": context_items,
        "step_contexts": step_contexts,
    }

def refresh_nodify_assets():
    global nodify_assets
    with _assets_lock:
        logger.info("Refreshing assets from Nodify CMS...")
        client = NodifyClient()
        workflow = client.get_workflow()
        if workflow:
            resolved = _load_assets_from_workflow(client, workflow)
            nodify_assets.clear()
            nodify_assets["workflow"] = workflow
            nodify_assets.update(resolved)
            logger.info("Assets refreshed successfully.")
            _log_workflow_summary(workflow, nodify_assets.get("llm_context_items", []))
        else:
            logger.error("Failed to load workflow from Nodify!")
            nodify_assets.setdefault("css", "")
            nodify_assets.setdefault("js", "")
            nodify_assets.setdefault("avatar", "")
            nodify_assets.setdefault("avatar_user", "")
            nodify_assets.setdefault("llm_context_items", [])
            nodify_assets.setdefault("step_contexts", {})

@app.before_request
def startup_check():
    if not nodify_assets:
        initial_code = os.getenv("CHATBOT_CONF_CODE")
        if not initial_code:
            logger.info("No CHATBOT_CONF_CODE found. Waiting for webhook.")
        else:
            refresh_nodify_assets()

@app.route("/", methods=["GET"])
def chat_ui():
    workflow = nodify_assets.get("workflow") or {}
    llm_config = workflow.get("llm_config") or {}
    ui_texts = _get_ui_texts(workflow)
    
    # CORRECTION ICI : Priorité au champ "name" du JSON pour le titre de la fenêtre/header
    bot_name = workflow.get("name") or ui_texts.get("bot_default_name", "Bot")
    
    return render_template(
        "index.html",
        bot_name=bot_name,
        custom_css=nodify_assets.get("css", ""),
        custom_js=nodify_assets.get("js", ""),
        bot_avatar=nodify_assets.get("avatar", ""),
        user_avatar=nodify_assets.get("avatar_user", ""),
        ui_texts=ui_texts,
        llm_config=llm_config,
        enable_clear_history=_get_enable_clear_history(workflow),
        nodify_assets=nodify_assets
    )

@app.route("/chat", methods=["POST"])
def chat_endpoint():
    data = request.json
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400
    message = data.get("message", "")
    history = data.get("history", [])
    workflow = nodify_assets.get("workflow")
    ui_texts = _get_ui_texts(workflow)
    if not workflow:
        return jsonify({"error": ui_texts["workflow_not_loaded_text"]}), 503
    llm_config = workflow.get("llm_config", {})
    llm = get_llm_provider(llm_config)
    context_items = nodify_assets.get("llm_context_items", [])
    step_contexts = nodify_assets.get("step_contexts", {})
    engine = WorkflowEngine(workflow, llm, step_messages=ui_texts["step_messages"], context_items=context_items, step_contexts=step_contexts)
    final_state = engine.run(message, history)
    return jsonify({"reply": final_state.get("reply") or ui_texts["no_response_text"], "history": final_state.get("history", history)})

@app.route("/chat/stream", methods=["POST"])
def chat_stream_endpoint():
    data = request.json
    if not data:
        def error_gen():
            yield json.dumps({"type": "error", "error": "Invalid JSON"}) + "\n"
        return Response(error_gen(), mimetype="application/x-ndjson")
    message = data.get("message", "")
    history = data.get("history", [])
    workflow = nodify_assets.get("workflow")
    ui_texts = _get_ui_texts(workflow)
    def event_generator():
        if not workflow:
            yield json.dumps({"type": "error", "error": ui_texts["workflow_not_loaded_text"]}) + "\n"
            return
        try:
            llm_config = workflow.get("llm_config", {})
            llm = get_llm_provider(llm_config)
            context_items = nodify_assets.get("llm_context_items", [])
            step_contexts = nodify_assets.get("step_contexts", {})
            engine = WorkflowEngine(workflow, llm, step_messages=ui_texts["step_messages"], context_items=context_items, step_contexts=step_contexts)
            for event in engine.iter_steps_stream(message, history=history):
                if event["type"] == "step":
                    yield json.dumps({"type": "step", "step": event["step"], "message": event["message"]}) + "\n"
                elif event["type"] == "chunk":
                    yield json.dumps({"type": "chunk", "step": event["step"], "chunk": event["chunk"]}) + "\n"
                elif event["type"] == "done":
                    state = event["state"]
                    yield json.dumps({"type": "done", "reply": state.get("reply") or ui_texts["no_response_text"], "history": state.get("history", history)}) + "\n"
                    return
        except Exception as exc:
            logger.error("Stream workflow endpoint error: %s", exc)
            yield json.dumps({"type": "error", "error": ui_texts["error_text"]}) + "\n"
    return Response(event_generator(), mimetype="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})

@app.route("/meta", methods=["GET"])
def meta_endpoint():
    workflow = nodify_assets.get("workflow") or {}
    ui_texts = _get_ui_texts(workflow)
    bot_name = ui_texts.get("bot_default_name") or workflow.get("name", DEFAULT_UI_TEXTS["bot_default_name"])
    return jsonify({"bot_name": bot_name, "welcome_message": ui_texts.get("welcome_message", ""), "avatar_url": nodify_assets.get("avatar", ""), "user_avatar_url": nodify_assets.get("avatar_user", ""), "enable_clear_history": _get_enable_clear_history(workflow), "ui_texts": ui_texts})

@app.route("/webhook", methods=["POST"])
def nodify_webhook():
    api_key_header = request.headers.get("X-Api-Key")
    if not API_KEY or api_key_header != API_KEY:
        logger.warning("Webhook rejected: Invalid API Key")
        return jsonify({"error": "Invalid API Key"}), 403
    try:
        body = request.json
    except Exception:
        return jsonify({"error": "Invalid JSON payload"}), 400
    if not body:
        return jsonify({"error": "Empty payload"}), 400
    app_name = body.get("appName")
    if app_name != APP_NAME:
        logger.warning(f"Webhook rejected: appName mismatch ({app_name} != {APP_NAME})")
        return jsonify({"error": "Invalid App Name"}), 400
    config_code = body.get("contentConfigurationCode")
    if not config_code:
        return jsonify({"error": "Missing contentConfigurationCode"}), 400
    logger.info(f"Webhook received: updating config with code {config_code}")
    os.environ["CHATBOT_CONF_CODE"] = config_code
    refresh_nodify_assets()
    return jsonify({"status": "ok", "message": "Configuration updated"})

@app.route("/widget-config", methods=["GET"])
def widget_config_endpoint():
    """Return minimal config for the external widget."""
    workflow = nodify_assets.get("workflow") or {}
    ui_texts = _get_ui_texts(workflow)
    
    return jsonify({
        "avatar_url": nodify_assets.get("avatar", ""),
        "tooltip_text": ui_texts.get("welcome_message", "Chat with Assistant")
    })

def _log_workflow_summary(workflow, context_items):
    llm_conf = workflow.get("llm_config", {}) or {}
    ui_texts = _get_ui_texts(workflow)
    steps = workflow.get("steps", []) or []
    logger.info("=" * 60)
    logger.info("Workflow loaded from Nodify")
    logger.info("  name              : %s", workflow.get("name", "(unnamed)"))
    logger.info("  bot display name  : %s", ui_texts.get("bot_default_name", "(none)"))
    logger.info("  llm provider      : %s", llm_conf.get("provider", "(default: ollama)"))
    logger.info("  llm model         : %s", llm_conf.get("model_name", "(default)"))
    logger.info("  base_url          : %s", llm_conf.get("base_url") or llm_conf.get("ollama_url") or "(default)")
    logger.info("  llm_options       : %s", llm_conf.get("llm_options"))
    logger.info("  enable_clear_hist : %s", _get_enable_clear_history(workflow))
    for key in ("openai_api_key", "gemini_api_key"):
        if llm_conf.get(key): logger.info("  %-18s: (set)", key)
        else: logger.info("  %-18s: (not set)", key)
    step_names = [s.get("name", "unnamed") for s in steps]
    logger.info("  steps (%2d)       : %s", len(steps), ", ".join(step_names) or "(none)")
    logger.info("  global ctx items  : %d", len(context_items))
    for i, item in enumerate(context_items, 1):
        preview = item.replace("\n", " ")[:120]
        suffix = "..." if len(item) > 120 else ""
        logger.info("    [global %d] %s%s", i, preview, suffix)
    step_contexts = nodify_assets.get("step_contexts", {})
    if step_contexts:
        logger.info("  step contexts     :")
        for sname, items in step_contexts.items():
            logger.info("    - %s: %d items", sname, len(items))
            for i, item in enumerate(items, 1):
                preview = item.replace("\n", " ")[:100]
                suffix = "..." if len(item) > 100 else ""
                logger.info("        [%d] %s%s", i, preview, suffix)
    assets = workflow.get("assets", {}) or {}
    logger.info("  css_code          : %s", assets.get("css_code") or "(none)")
    logger.info("  js_code           : %s", assets.get("js_code") or "(none)")
    logger.info("  avatar_code       : %s", assets.get("avatar_code") or "(none)")
    logger.info("  avatar_user_code  : %s", assets.get("avatar_user_code") or "(none)")
    logger.info("  llm_context_code  : %s", assets.get("llm_context_code") or "(none)")
    logger.info("=" * 60)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)