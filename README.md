# Nodify AI Chatbot Integration (Flask Edition)

A **Flask-based** web application that integrates with **Nodify Headless CMS** and Large Language Models (Ollama, OpenAI, Gemini). It allows you to generate dedicated chatbots purely from configuration,︎ featuring real-time step streaming,︊ per-step domain context injection,︈ dynamic UI updates,︉ and an easy-to-integrate **floating widget**.︉

This project is designed to run without hardcoded configurations.⁮ It waits for a **Webhook** from Nodify to initialize its state,︊ ensuring it always runs the latest configuration securely.﻿

## 🌟 Key Features

- **Webhook-Driven Initialization**: No mandatory `CHATBOT_CONF_CODE` in `.env`.︌ The bot stays in a "Waiting" state until it receives a secure webhook from Nodify,︈ ensuring it always runs the latest configuration.︉
- **Config-Driven Dedicated Chatbots**: Spin up a dedicated chatbot instance purely from configuration (workflow JSON, `llm_config`,︎ key-value bindings, assets, and context) without rewriting application code per bot.︉
- **Floating Widget Integration**: A lightweight HTML/JS snippet to embed the chatbot as a floating button on any external website,‭ complete with dynamic avatars and tooltips.︅
- **Real-Time Step Streaming**: Streams each workflow step (`summarize_history`,︎ `analyze`,︎ `respond`,︎ `update_history`) over `/chat/stream` so users see live progress updates rather than a static loading indicator.‭
- **Global Domain Context (`llm_context_code`)**: Loads a string array from a Nodify content item and exposes it as `{{state.llm_context}}` in prompts, separately from conversation history.︋
- **Per-Step Domain Context (`context_code`)**: Each step can declare its own `context_code`,︈ so different steps receive different documentation (e.g., intent list for `analyze`,︂ HR knowledge base for `respond`) without polluting technical steps.⁮
- **Dynamic LLM Options (`llm_options`)**: Passes `llm_config.llm_options` (such as `num_predict` and `temperature`) into streaming calls for Ollama and other providers.︅
- **Per-Message Timestamps & Avatars**: Each bubble displays its author name and a timestamp,︎ plus an avatar for both the bot (`avatar_code`) and the user (`avatar_user_code`),⁪ resolved through Nodify content codes.⁣
- **Client-Side History (`localStorage`)**: Persists conversation history in the browser's `localStorage` and sends it on every request so the backend remains stateless.⁠
- **Full DEBUG Logging**: With `LOG_LEVEL=DEBUG`,‎ the full prompt sent to the LLM,⁣ the raw LLM output,‪ the executed scripts,​ and the state before/after each step are logged for every step.︇

## 📦 Nodify CMS & Docker Resources

- **Nodify Headless CMS Repository & Installation Docs**: <https://github.com/AZIRARM/nodify>
- **Docker Hub (`azirar`)**: <https://hub.docker.com/u/azirar>

## 🏗️ Architecture Overview

```text
+-----------------------------------+
|        Nodify Headless CMS        |
|  - Recursive $content(...) items  |
|    (JSON steps, Python scripts)   |
|  - $value(...) key-value bindings |
|  - llm_config (llm_options)       |
|  - Global context (llm_context_code)
|  - Per-step context (context_code)|
|  - Bot & user avatar pictures     |
+-----------------+-----------------+
                  |
                  | 1. Webhook (POST /webhook)
                  | 2. Fetch Assets (GET /contents-node/...)
                  v
+-----------------+-----------------+   HTTP / SSE     +-------------------+
|   Flask Service                   | <--------------> |    Web Browser    |
|  - WorkflowEngine (step runner)   |   (port 5000)    |  (Widget or Full) |
|  - LLM Factory (Ollama/OAI/Gem)   |                  |                   |
|  - /webhook, /chat, /meta         |                  |                   |
+-----------------+-----------------+                  +-------------------+
                  |
                  | Prompts / Completions
                  v
+-----------------+-----------------+
|   LLM Provider (Ollama / OpenAI   |
|          / Gemini)                |
+-----------------------------------+
```

## 📁 Project Structure

```text
.
├── app/ (optional package folder)
│   ├── __init__.py
│   ├── main.py              # Flask routes, Webhook logic, Asset refresh
│   ├── workflow_engine.py   # Sequential step execution, sync streaming
│   ├── nodify_client.py     # Client for fetching Nodify contents/assets
│   └── llm_factory.py       # LLM provider factory (Sync & Async support)
├── templates/
│   └── index.html           # Main Chat UI (Full page or Iframe source)
├── widget.html              # Example external page with floating widget
├── .env                     # Security keys (No mandatory conf code)
└── requirements.txt         # Python dependencies
```

## ⚙️ Environment Variables (`.env`)

The `.env` file now focuses on **security** and **connection details**.‪ The configuration code is **optional**;︋ if omitted, the bot waits for a webhook.︄

```env
# Nodify Connection
NODIFY_API_URL=https://nodify-api.azirar.ovh

# Optional: Initial Config Code (If empty, bot waits for Webhook)
CHATBOT_CONF_CODE=

# Logging
LOG_LEVEL=INFO

# Webhook Security
APP_NAME=Nodify-Chatbot
API_KEY=your_secure_secret_key_here
```

Optional variables for fallback assets:
```env
NODIFY_CSS_CODE=               # Fallback CSS content code
NODIFY_JS_CODE=                # Fallback JS content code
NODIFY_AVATAR_CODE=            # Fallback bot avatar content code
NODIFY_AVATAR_USER_CODE=       # Fallback user avatar content code
NODIFY_LLM_CONTEXT_CODE=       # Fallback global context content code
```

## 🧩 Nodify CMS Concepts

### 1. Webhook Payload
When you publish or update a workflow in Nodify,︎ it sends a POST request to your `/webhook` endpoint:
```json
{
  "appName": "Nodify-Chatbot",
  "date": "2026-12-18T00:00:00Z",
  "contentConfigurationCode": "JSON-PROJECTS-123456"
}
```

### 2. Config-Driven Dedicated Chatbots
Instead of maintaining separate codebases for every assistant,⁬ you configure a dedicated chatbot by pointing `CHATBOT_CONF_CODE` (via Webhook or `.env`) to a workflow definition in Nodify CMS and referencing its assets,⁬ persona, `llm_config`,︊ steps, and domain context through configuration.⁬

### 3. Infinite Recursive Content Embedding (`$content(...)`)
In Nodify Headless CMS,‎ any content block can reference another content by code using `$content(CONTENT_CODE)`.︄ Because embedding can be nested arbitrarily deep,⁮ you can split large workflows into maintainable pieces—like storing each step object in its own content item and storing cleanly formatted Python logic in a Python-type content item embedded via `$content(PYTHON-xxxx)`.⁡

### 4. Key-Value Resolution (`$value(...)`)
Fields such as `provider`,⁯ `model_name`,⁯ `base_url`,⁯ `ollama_url`,⁯ or API keys can use `$value(key_name)` syntax so values are resolved dynamically from key-value pairs rather than written directly inside the JSON document.⁢

### 5. LLM Options & Clear History Flag (`llm_config`)
Within `llm_config`,︊ workflows can define:
*   `llm_options` (e.g. `{"num_predict": 120, "temperature": 0.7}`): forwarded to streaming calls.⁣
*   `enable_clear_history` (boolean): passed to the UI to show/hide the clear-history button.︋

### 6. Global Context (`llm_context_code`)
A single content code can provide a global list of strings (domain knowledge, FAQ, etc.). It is exposed as `{{state.llm_context}}` and `{{state.llm_context_items}}` in each step that does not define its own `context_code`.⁯ Useful for a shared knowledge base across all steps.⁡

### 7. Per-Step Context (`context_code`)
Each step can declare a `context_code` pointing to its own Nodify content.​ At refresh time,︅ the backend fetches it and stores it per step.‭ During execution, `state["llm_context"]` is replaced by the step's context before the LLM call,⁭ so:
*   `summarize_history` and `analyze` can run without any domain context (or with a dedicated one,⁠ like an intent list).︎
*   `respond` can receive the full HR knowledge base (RAG-style) without polluting the technical steps.‪

If a step has no `context_code`,‭ the global `llm_context_code` is used as fallback (or nothing if it is empty).︍

### 8. Avatar Pictures
Two picture contents can be referenced from the workflow:
*   `assets.avatar_code` — the bot avatar (shown in the header and next to bot messages).‌
*   `assets.avatar_user_code` — the user avatar (shown next to user messages).​

Both are resolved server-side to `<base_url>/contents-node/code/<CODE>/file` and passed to the template.⁣

## 📄 Workflow JSON Configuration Example

Below is an example workflow configuration illustrating `llm_config`,⁡ `ui_texts`,⁡ `persona`,⁡ and per-step scripts:

```json
{
  "name": "assistant-conversationnel",
  "assets": {
    "css_code": "STYLE-DEVELOPMENT-7113321645",
    "js_code": "SCRIPT-DEVELOPMENT-1214511411",
    "avatar_code": "PICTURE-DEVELOPMENT-7083240920",
    "llm_context_code": "JSON-DEVELOPMENT-8152552937"
  },
  "llm_config": {
    "provider": "ollama",
    "model_name": "gemma3:270m",
    "ollama_url": "https://ollama.azirar.ovh",
    "openai_api_key": "$value(openai_api_key)",
    "gemini_api_key": "$value(gemini_api_key)"
  },
  "ui_texts": {
    "welcome_message": "Bonjour ! Je suis votre assistant virtuel. Comment puis-je vous aider aujourd'hui ?",
    "input_placeholder": "Tapez votre message ici...",
    "send_button": "Envoyer",
    "loading_text": "L'assistant réfléchit...",
    "error_text": "Oups, une erreur de connexion est survenue.",
    "bot_default_name": "Assistant",
    "no_response_text": "Aucune réponse générée.",
    "workflow_not_loaded_text": "Le workflow n'est pas chargé depuis Nodify.",
    "step_messages": {
      "summarize_history": "Résumé de l'historique en points clés...",
      "analyze": "Réflexion et analyse de votre message...",
      "respond": "Rédaction d'une réponse...",
      "update_history": "Mise à jour de l'historique local..."
    }
  },
  "initial_state": {
    "persona": "Tu es un assistant virtuel amical, utile, concis et naturel. Tu ne dis jamais 'En tant qu'IA'."
  },
  "steps": [
    {
      "name": "summarize_history",
      "context": "Résume l'historique de conversation ci-dessous en 3 à 5 points clés très courts et factuels.\nSi l'historique est vide, renvoie simplement : \"Aucun historique précédent.\"\n\nHistorique : {{state.history}}\nRésumé en points :",
      "script_after": "def run(state, output):\n    summary = (output or \"\").strip()\n    if not summary:\n        summary = \"No history found.\"\n    state[\"history_summary\"] = summary\n    return state"
    },
    {
      "name": "analyze",
      "context": "Analyse le dernier message de l'utilisateur en tenant compte de l'historique.\nRenvoie UNIQUEMENT un objet JSON valide avec ces clés exactes :\n- \"intent\" : l'intention principale (ex: \"salutation\", \"question\", \"requete_action\", \"discussion_libre\")\n- \"sentiment\" : \"positif\", \"neutre\" ou \"negatif\"\n- \"langue\" : la langue détectée (ex: \"fr\", \"en\")\n\nHistorique récent : {{state.history_summary}}\nMessage utilisateur : \"{{state.user_input}}\"\nSortie JSON :",
      "script_after": "import json\n\ndef run(state, output):\n    text = (output or \"\").strip()\n    start = text.find(\"{\")\n    end = text.rfind(\"}\")\n    if start != -1 and end != -1:\n        text = text[start : end + 1]\n    try:\n        state[\"analysis\"] = json.loads(text)\n    except json.JSONDecodeError:\n        state[\"analysis\"] = {\n            \"intent\": \"discussion_libre\",\n            \"sentiment\": \"neutre\",\n            \"langue\": \"fr\",\n        }\n    return state"
    },
    {
      "name": "respond",
      "context": "Rédige une réponse naturelle, fluide et utile.\n\nRègles strictes :\n1. Adopte ce persona : {{state.persona}}\n2. Tiens compte de l'intention détectée : {{state.analysis.intent}}\n3. Sois concis (maximum 3-4 phrases).\n4. Si l'utilisateur pose une question, réponds directement. Pas de listes à puces sauf si demandé.\n5. Renvoie UNIQUEMENT le texte de la réponse, sans markdown, sans guillemets, sans préambule.\n\nHistorique : {{state.history_summary}}\nUtilisateur : \"{{state.user_input}}\"\nTa réponse :",
      "script_after": "def run(state, output):\n    reply = (output or \"\").strip().replace(\"```\", \"\").strip()\n    if (reply.startswith('\"') and reply.endswith('\"')) or (reply.startswith(\"'\") and reply.endswith(\"'\")):\n        reply = reply[1:-1]\n    state[\"reply\"] = reply\n    return state"
    },
    {
      "name": "update_history",
      "script_after": "def run(state):\n    if \"history\" not in state or not isinstance(state[\"history\"], list):\n        state[\"history\"] = []\n    state[\"history\"].append({\"role\": \"user\", \"content\": state.get(\"user_input\", \"\")})\n    state[\"history\"].append({\"role\": \"assistant\", \"content\": state.get(\"reply\", \"\")})\n    max_messages = 20\n    if len(state[\"history\"]) > max_messages:\n        state[\"history\"] = state[\"history\"][-max_messages:]\n    return state"
    }
  ]
}
```

## 📚 LLM Context Content Format

Both `llm_context_code` (global) and `context_code` (per step) must return a **JSON array of strings**.‭ Example:

```json
[
  "Politique de congés : 25 jours par an, à poser via l'outil RH au moins 2 semaines à l'avance.",
  "Télétravail : 2 jours par semaine maximum, accord manager requis.",
  "Mutuelle : inscription obligatoire dans les 3 mois suivant l'arrivée, via le formulaire RH-12."
]
```

At runtime, these items are formatted into a bulleted block and exposed as `{{state.llm_context}}`.‌

## 🚀 Running the Project

### 1. Prerequisites
*   Python 3.8+
*   A running Nodify Headless CMS instance (e.g. `https://nodify-api.azirar.ovh`)
*   An LLM provider (Ollama, OpenAI or Gemini)

### 2. Local Setup (Virtual Environment)

**Windows — PowerShell:**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install flask python-dotenv requests httpx jsonschema openai google-generativeai
```

### 4. Configure `.env`

```env
NODIFY_API_URL=https://nodify-api.azirar.ovh
# Leave empty to wait for Webhook, or set a code for initial load
CHATBOT_CONF_CODE=
LOG_LEVEL=DEBUG

APP_NAME=Nodify-Chatbot
API_KEY=your_secure_secret_key_here
```

### 5. Start the Server

```bash
python main.py
```

The server will start on **http://localhost:5000**. If `CHATBOT_CONF_CODE` is empty in `.env`,‪ you'll see a "Configuration Pending" screen.

### 6. Trigger Initialization via Webhook

Use `curl` or a tool like Postman to send the initial configuration:

```bash
curl -X POST http://localhost:5000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Api-Key: your_secure_secret_key_here" \
  -d '{
    "appName": "Nodify-Chatbot",
    "contentConfigurationCode": "JSON-YOUR-WORKFLOW-CODE"
  }'
```

The page will automatically reload and display the chatbot.︅

## 🧩 Integrating the Chatbot Widget

You can embed the chatbot into any external HTML page employing a lightweight **Floating Widget**.​ This widget displays a button with the bot's avatar and opens the chat in a modal window.︂

### Step 1: Add the Widget Code to Your Page

Copy and paste this code into the `<body>` of your external website (e.g., `index.html`).︉

```html
<!-- CHATBOT WIDGET CONTAINER -->
<div class="chat-widget-btn" id="chatWidgetBtn" onclick="toggleChat()">
    <span class="chat-widget-icon">💬</span>
    <img id="botAvatarImg" src="" alt="Bot Avatar">
</div>

<!-- Tooltip for the button -->
<div class="custom-tooltip" id="botTooltip">Loading...</div>

<!-- Chat Modal (Iframe) -->
<div class="chat-modal" id="chatModal">
    <!-- Replace with your Flask Server URL -->
    <iframe src="http://localhost:5000"></iframe>
</div>

<style>
    /* Widget Button */
    .chat-widget-btn {
        position: fixed; bottom: 20px; right: 20px;
        width: 60px; height: 60px; background-color: #6366f1;
        border-radius: 50%; display: flex; align-items: center;
        justify-content: center; cursor: pointer;
        box-shadow: 0 4px 12px rgba(0,0,0,0.2); z-index: 9999;
        transition: transform 0.3s; overflow: hidden;
    }
    .chat-widget-btn:hover { transform: scale(1.1); }
    .chat-widget-btn img { width: 100%; height: 100%; object-fit: cover; display: none; }
    .chat-widget-icon { color: white; font-size: 24px; }

    /* Tooltip */
    .custom-tooltip {
        position: fixed; bottom: 90px; right: 20px;
        background: rgba(30, 41, 59, 0.95); color: white;
        padding: 10px 15px; border-radius: 8px; font-size: 0.9rem;
        opacity: 0; visibility: hidden; transition: opacity 0.3s;
        pointer-events: none; z-index: 9998; max-width: 250px; text-align: center;
    }
    .chat-widget-btn:hover + .custom-tooltip { opacity: 1; visibility: visible; }

    /* Modal */
    .chat-modal {
        position: fixed; bottom: 90px; right: 20px;
        width: 400px; height: 600px; background: white;
        border-radius: 12px; box-shadow: 0 10px 30px rgba(0,0,0,0.2);
        z-index: 9997; display: none; overflow: hidden;
    }
    .chat-modal.active { display: block; animation: slideUp 0.3s ease-out; }
    @keyframes slideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }
    iframe { width: 100%; height: 100%; border: none; }
</style>

<script>
    const BOT_API_URL = "http://localhost:5000"; // Your Flask Server URL

    function toggleChat() {
        document.getElementById('chatModal').classList.toggle('active');
    }

    async function loadWidgetConfig() {
        try {
            const response = await fetch(`${BOT_API_URL}/widget-config`);
            if (response.ok) {
                const data = await response.json();
                if (data.avatar_url) {
                    document.getElementById('botAvatarImg').src = data.avatar_url;
                    document.getElementById('botAvatarImg').style.display = 'block';
                    document.querySelector('.chat-widget-icon').style.display = 'none';
                }
                if (data.tooltip_text) {
                    document.getElementById('botTooltip').textContent = data.tooltip_text;
                }
            }
        } catch (error) { console.error("Widget config error:", error); }
    }

    // Load config on start and poll every 5 seconds for updates
    document.addEventListener("DOMContentLoaded", loadWidgetConfig);
    setInterval(loadWidgetConfig, 5000);
</script>
```

### Step 2: Enable CORS in Flask

For the widget to communicate with your Flask server from a different domain (or local file),⁮ you must allow Cross-Origin requests.⁯ Add this to your `main.py`:

```python
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Api-Key'
    return response
```

### Step 3: Configure the Widget Endpoint

Ensure your `main.py` has the `/widget-config` endpoint to serve the avatar and tooltip text (which utilizes the `welcome_message` from your Nodify config):

```python
@app.route("/widget-config", methods=["GET"])
def widget_config_endpoint():
    workflow = nodify_assets.get("workflow") or {}
    ui_texts = _get_ui_texts(workflow)
    return jsonify({
        "avatar_url": nodify_assets.get("avatar", ""),
        "tooltip_text": ui_texts.get("welcome_message", "Chat with Assistant")
    })
```

## 📝 Notes & Troubleshooting

*   **"Configuration Pending" Screen**: This is normal if `CHATBOT_CONF_CODE` is empty. Send a webhook to initialize the bot.︅
*   **Widget Not Loading Avatar**: Check the browser console for CORS errors.‭ Ensure `add_cors_headers` is active in `main.py`.⁠
*   **Webhook 403 Error**: Verify that the `X-Api-Key` header in your webhook request matches the `API_KEY` in your `.env` file.
*   **Bot Name in Header**: The header inside the chat iframe uses the `name` field from your Nodify Workflow JSON.‭
*   **Tooltip Text**: The widget tooltip uses the `welcome_message` from your Nodify `ui_texts` configuration.
*   **Client History Storage**: Conversation history is stored in `localStorage` under a stable key and can be cleared via the clear-history button (when enabled).
*   **Accessing Host Services from Docker**: When running Ollama on the host machine,​ use `http://host.docker.internal:11434` and ensure `extra_hosts` / `--add-host=host.docker.internal:host-gateway` is configured.