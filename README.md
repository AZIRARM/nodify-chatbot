# Nodify AI Chatbot Integration

A FastAPI-based web application that integrates with **Nodify Headless CMS** and Large Language Models (Ollama, OpenAI, Gemini) so that a single configuration generates a dedicated chatbot—runnable via Docker—with real-time step streaming, per-step domain context injection, dynamic `llm_options` propagation, per-message timestamps and avatars, live UI refresh, conditional clear-history support, and client-side history persistence.

This repository ships with example configurations such as **BlagBot** (a joke-telling assistant) and **`conteur-enfant`** (a children's story assistant), configured from Nodify.

## 🌟 Key Features

- **Config-Driven Dedicated Chatbots**: Spin up a dedicated chatbot instance purely from configuration (workflow JSON, `llm_config`, key-value bindings, assets, and context) without rewriting application code per bot.
- **Docker & Compose Ready**: Runs cleanly in containers via `Dockerfile` and `docker-compose.yml` (exposing port `8000` and loading `.env`), with `host.docker.internal` support when connecting to local services such as Ollama on the host.
- **Recursive Content Embedding (`$content(...)`)**: Nodify contents can embed other contents recursively without depth limits—including JSON workflow steps, domain context lists, and cleanly formatted Python content items (`$content(PYTHON-xxxx)`) used for `script_before` or `script_after`.
- **Key-Value Bindings (`$value(...)`)**: Dynamically resolves configuration values (such as LLM providers, model names, endpoints, and API keys) from key-value settings rather than hardcoding them into the workflow JSON.
- **Dynamic LLM Options (`llm_options`)**: Passes `llm_config.llm_options` (such as `num_predict` and `temperature`) into async streaming calls (`agenerate_stream`) for Ollama (`options` payload field) and exposes `llm_config` to the template and `/meta`.
- **Localization & Translations (`translate`)**: Supports translating UI texts, prompts, and messages through Nodify translation capabilities so workflows and interfaces can adapt to target languages cleanly.
- **Real-Time Step Streaming**: Streams each workflow step (`summarize_history`, `analyze`, `respond`, `update_history`) over `/chat/stream` so users see live progress updates rather than a static loading indicator.
- **Global Domain Context (`llm_context_code`)**: Loads a string array from a Nodify content item and exposes it as `{{state.llm_context}}` in prompts, separately from conversation history.
- **Per-Step Domain Context (`context_code`)**: Each step can declare its own `context_code`, so different steps receive different documentation (e.g. intent list for `analyze`, HR knowledge base for `respond`) without polluting technical steps. Resolved at refresh time and applied only to the matching step.
- **Per-Message Timestamps & Avatars**: Each bubble displays its author name and a `DD/MM/YYYY HH:MM:SS` timestamp, plus an avatar for both the bot (`avatar_code`) and the user (`avatar_user_code`), resolved through Nodify content codes.
- **Configurable Clear Conversation History**: Gated by `enable_clear_history` (in `llm_config` or `ui_texts`, serialized into `#bot-config` and returned by `/meta`), showing a clear-history button (`#clear-history-btn`, confirmation label via `clear_confirm_text`) that wipes the `localStorage` history and re-renders the welcome message.
- **Live UI Refresh (`GET /meta`)**: The front-end polls `/meta` every 15 s so that the bot name, avatar, and `enable_clear_history` update without reloading the page when Nodify content changes.
- **Client-Side History (`localStorage`)**: Persists conversation history in the browser's `localStorage` under a stable key (`nodify_chat_history_v1`) and sends it on each request so the backend remains stateless.
- **Full DEBUG Logging**: With `LOG_LEVEL=DEBUG`, the full prompt sent to the LLM, the raw LLM output, the executed scripts, and the state before/after each step are logged for every step.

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
|  - llm_config (llm_options,       |
|    enable_clear_history)          |
|  - translate localization rules   |
|  - Global context (llm_context_code)
|  - Per-step context (context_code)|
|  - Bot & user avatar pictures     |
+-----------------+-----------------+
                  |
                  | Fetches workflow, nested contents & assets
                  v
+-----------------+-----------------+   HTTP / SSE     +-------------------+
|   Dockerized FastAPI Service      | <--------------> |    Web Browser    |
|  - WorkflowEngine (step runner)   |   (port 8000 /   |  (#bot-config,    |
|  - LLM Factory (Ollama/OAI/Gem)   |    8001 / 8002)  |   localStorage,   |
|    with llm_options in stream     |                  |   /meta polling,  |
|  - /chat, /chat/stream, /meta     |                  |   timestamps)     |
+-----------------+-----------------+                  +-------------------+
                  |
                  | Prompts / Completions + options
                  v
+-----------------+-----------------+
|   LLM Provider (Ollama / OpenAI   |
|          / Gemini)                |
+-----------------------------------+

```

## 📁 Project Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI routes, startup/periodic reload, SSE streaming, /meta, llm_config injection
│   ├── workflow_engine.py   # Sequential step execution, per-step context, async stream options, logging
│   ├── nodify_client.py     # Client for fetching Nodify contents and assets
│   ├── llm_factory.py       # LLM provider factory (Ollama, OpenAI, Gemini) & agenerate_stream(llm_options=...)
│   └── templates/
│       └── index.html       # Chat UI template (#bot-config, clear button, localStorage, timestamps & avatars)
├── Dockerfile               # Python 3.11 slim image running Uvicorn on port 8000
├── docker-compose.yml       # Service definition, port mapping & .env configuration
├── .env                     # Minimal environment variables (Nodify API URL & workflow code)
└── README.md                # Project documentation

```

## ⚙️ Environment Variables (`.env`)

The `.env` file configures the production Nodify CMS endpoint, default workflow code, reload interval, and log level:

```env
NODIFY_API_URL=[https://nodify-api.azirar.ovh](https://nodify-api.azirar.ovh)
NODIFY_WORKFLOW_CODE=JSON-IA_PROJECTS-7293134221
NODIFY_RELOAD_INTERVAL=60
LOG_LEVEL=DEBUG

```

Optional variables:

```env
NODIFY_STATUS=                 # Filter contents by status (leave empty for all)
NODIFY_CSS_CODE=               # Fallback CSS content code
NODIFY_JS_CODE=                # Fallback JS content code
NODIFY_AVATAR_CODE=            # Fallback bot avatar content code
NODIFY_AVATAR_USER_CODE=       # Fallback user avatar content code
NODIFY_LLM_CONTEXT_CODE=       # Fallback global context content code

```

## 🧩 Nodify CMS Concepts

### 1. Config-Driven Dedicated Chatbots

Instead of maintaining separate codebases for each assistant, you configure a dedicated chatbot by pointing `NODIFY_WORKFLOW_CODE` to a workflow definition in Nodify CMS and referencing its assets, persona, `llm_config`, steps, and domain context through configuration.

### 2. Infinite Recursive Content Embedding (`$content(...)`)

In Nodify Headless CMS, any content block can reference another content by code using `$content(CONTENT_CODE)`. Because embedding can be nested arbitrarily deep, you can split large workflows into maintainable pieces—such as storing each step object in its own content item and storing cleanly formatted Python logic in a Python-type content item embedded via `$content(PYTHON-xxxx)`.

### 3. Key-Value Resolution (`$value(...)`)

Fields such as `provider`, `model_name`, `base_url`, `ollama_url`, or API keys can use `$value(key_name)` syntax so values are resolved dynamically from key-value pairs rather than written directly inside the JSON document.

### 4. LLM Options & Clear History Flag (`llm_config`)

Within `llm_config`, workflows can define:

* `llm_options` (e.g. `{"num_predict": 120, "temperature": 0.7}`): forwarded to `agenerate_stream(..., llm_options=...)` and included as `"options"` in Ollama `/api/generate` streaming requests when non-empty.
* `enable_clear_history` (boolean): passed from `chat_ui` (`GET /`) into `index.html` (`#bot-config`) and exposed in `GET /meta` so the UI and custom JS can show or hide `#clear-history-btn`.

### 5. Translations (`translate`)

UI strings, step status labels, and prompt instructions can leverage Nodify's `translate` mechanism to manage multilingual variants centrally without duplicating workflow logic per language.

### 6. Global Context (`llm_context_code`)

A single content code can provide a global list of strings (domain knowledge, FAQ, etc.). It is exposed as `{{state.llm_context}}` and `{{state.llm_context_items}}` in every step that does not define its own `context_code`. Useful for a shared knowledge base across all steps.

### 7. Per-Step Context (`context_code`)

Each step can declare a `context_code` pointing to its own Nodify content. At refresh time, the backend fetches it and stores it per step. During execution, `state["llm_context"]` is replaced by the step's context before the LLM call, so:

* `summarize_history` and `analyze` can run without any domain context (or with a dedicated one, like an intent list).
* `respond` can receive the full HR knowledge base (RAG-style) without polluting the technical steps.

If a step has no `context_code`, the global `llm_context_code` is used as fallback (or nothing if it is empty).

### 8. Avatar Pictures

Two picture contents can be referenced from the workflow:

* `assets.avatar_code` — the bot avatar (shown in the header and next to bot messages).
* `assets.avatar_user_code` — the user avatar (shown next to user messages).

Both are resolved server-side to `<base_url>/contents/code/<CODE>/file` and passed to the template.

## 📄 Workflow JSON Configuration Example

Below is an example workflow configuration illustrating `llm_config` (`enable_clear_history` and `llm_options`), `ui_texts`, `persona`, and per-step scripts:

```json
{
  "name": "conteur-enfant",
  "assets": {
    "css_code": "STYLE-IA_PROJECTS-0604292673",
    "js_code": "SCRIPT-IA_PROJECTS-6017957808",
    "avatar_code": "PICTURE-IA_PROJECTS-8022191368",
    "avatar_user_code": "PICTURE-IA_PROJECTS-9552899736"
  },
  "llm_config": {
    "provider": "ollama",
    "model_name": "nodify-ai",
    "base_url": "[https://ollama.azirar.ovh/](https://ollama.azirar.ovh/)",
    "ollama_url": "[https://ollama.azirar.ovh/](https://ollama.azirar.ovh/)",
    "openai_api_key": "$value(openai_api_key)",
    "gemini_api_key": "$value(gemini_api_key)",
    "enable_clear_history": true,
    "llm_options": {
      "num_predict": 120,
      "temperature": 0.7
    }
  },
  "ui_texts": {
    "welcome_message": "Bonjour ! Je suis Conteur, ton ami qui raconte des histoires. Tu veux une histoire sur quoi aujourd'hui ?",
    "input_placeholder": "Dis-moi un animal, un lieu ou un personnage...",
    "send_button": "Envoyer",
    "loading_text": "Conteur invente ton histoire...",
    "error_text": "Oups, Conteur s'est un peu perdu. Réessaie !",
    "bot_default_name": "Conteur",
    "no_response_text": "Conteur n'a pas trouvé d'histoire cette fois.",
    "workflow_not_loaded_text": "Le conteur n'est pas prêt, réessaie dans un instant.",
    "clear_confirm_text": "Effacer toutes les histoires de la conversation ?",
    "step_messages": {
      "respond": "Conteur invente ton histoire...",
      "update_history": "Conteur range son carnet..."
    }
  },
  "initial_state": {
    "persona": "Tu es Conteur, un conteur pour enfants de 4 à 8 ans. Tu racontes une histoire courte et joyeuse en 4 à 8 phrases simples. Pas de violence, pas de peur, pas de morale compliquée. Termine par une fin heureuse. Ne pose pas de questions : raconte directement l'histoire."
  },
  "steps": [
    {
      "name": "respond",
      "context": "{{state.persona}}\n\nL'enfant demande : \"{{state.user_input}}\"\n\nRaconte une histoire courte (5 à 8 phrases) sur ce thème. Commence directement par l'histoire, sans introduction. Finis par une fin heureuse.\n\nHistoire :",
      "script_after": "def run(state, output):\n    reply = (output or \"\").strip().replace(\"```\", \"\").strip()\n\n    if (\n        (reply.startswith('\"') and reply.endswith('\"'))\n        or (reply.startswith(\"'\") and reply.endswith(\"'\"))\n    ):\n        reply = reply[1:-1]\n\n    state[\"reply\"] = reply\n\n    return state"
    },
    {
      "name": "update_history",
      "script_after": "def run(state, output=None):\n    reply_text = (output or state.get(\"reply\") or \"\").strip()\n    if reply_text:\n        state[\"reply\"] = reply_text\n\n    history = state.get(\"history\")\n    if not isinstance(history, list):\n        history = []\n\n    user_msg = (state.get(\"user_input\") or \"\").strip()\n    if user_msg:\n        history.append({\"role\": \"user\", \"content\": user_msg})\n    if reply_text:\n        history.append({\"role\": \"assistant\", \"content\": reply_text})\n\n    state[\"history\"] = history[-20:]\n    return state"
    }
  ]
}

```

### Example: adding a per-step `context_code` (HR bot)

For an HR assistant, the `respond` step can reference an HR knowledge base while `analyze` and `summarize_history` remain untouched:

```json
{
  "name": "respond",
  "context_code": "JSON-RH-KNOWLEDGE-001",
  "context": "Rédige une réponse en te basant sur la documentation RH ci-dessous.\n\nDocumentation RH :\n{{state.llm_context}}\n\nHistorique : {{state.history_summary}}\nUtilisateur : \"{{state.user_input}}\"\nTa réponse :",
  "script_after": "..."
}

```

The content `JSON-RH-KNOWLEDGE-001` is a JSON array of strings (one per section). It is fetched at refresh, stored per step, and injected only into `respond`.

## 📚 LLM Context Content Format

Both `llm_context_code` (global) and `context_code` (per step) must return a **JSON array of strings**. Example:

```json
[
  "Politique de congés : 25 jours par an, à poser via l'outil RH au moins 2 semaines à l'avance.",
  "Télétravail : 2 jours par semaine maximum, accord manager requis.",
  "Mutuelle : inscription obligatoire dans les 3 mois suivant l'arrivée, via le formulaire RH-12."
]

```

At runtime, these items are formatted into a bulleted block and exposed as `{{state.llm_context}}`:

```text
- Politique de congés : 25 jours par an, à poser via l'outil RH au moins 2 semaines à l'avance.
- Télétravail : 2 jours par semaine maximum, accord manager requis.
- Mutuelle : inscription obligatoire dans les 3 mois suivant l'arrivée, via le formulaire RH-12.

```

## 🚀 Running the Project

### 1. Prerequisites

* Python 3.11+ (3.13 works too)
* A running Nodify Headless CMS instance (e.g. `[https://nodify-api.azirar.ovh](https://nodify-api.azirar.ovh)`)
* An LLM provider (Ollama, OpenAI or Gemini)

### 2. Local Setup (Virtual Environment)

**Windows — Git Bash / MINGW64:**

```bash
python -m venv venv
source venv/Scripts/activate

```

**Windows — cmd:**

```bash
python -m venv venv
venv\Scripts\activate.bat

```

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

> ⚠️ On Windows the activation script lives in `venv/Scripts/`, not `venv/bin/`. Using `source venv/bin/activate` on Git Bash will fail with `No such file or directory`.

### 3. Install Dependencies

```bash
python -m pip install "uvicorn[standard]" fastapi requests python-dotenv openai google-generativeai pydantic

```

> Use `python -m pip` (not bare `pip`) to make sure packages land in the active venv.

### 4. Configure `.env`

```env
NODIFY_API_URL=https://nodify-api.azirar.ovh
NODIFY_WORKFLOW_CODE=JSON-IA_PROJECTS-7293134221
NODIFY_RELOAD_INTERVAL=60
LOG_LEVEL=DEBUG

```

### 5. Start the Server

```bash
python -m uvicorn app.main:app --reload --port 8002

```

Then open [http://127.0.0.1:8002](http://127.0.0.1:8002) in your browser.

> Running `uvicorn` directly may fail with `uvicorn: command not found` if the venv's `Scripts/` directory is not on `PATH`. `python -m uvicorn ...` avoids that problem entirely and is the recommended form.

Because `LOG_LEVEL=DEBUG` is set in `.env`, startup will display full DEBUG logs (prompts, LLM parameters, options, scripts, state per step).

### 6. Running with Docker

Configure `.env`, then:

**Docker Compose:**

```bash
docker compose up -d --build

```

**Docker directly:**

```bash
docker build -t nodify-chatbot .
docker run -d -p 8000:8000 --env-file .env --add-host=host.docker.internal:host-gateway nodify-chatbot

```

Open `[http://127.0.0.1:8000](http://127.0.0.1:8000)` in your browser.

To monitor DEBUG logs from the container: `docker logs -f <container>`.

## 🧪 Testing Workflow Steps & Context

### Step Progression

When you send a message via `/chat/stream`, the UI updates with the configured messages for each step:

1. `summarize_history` — Summarizes prior turns into brief bullet points (or notes there is no prior history).
2. `analyze` — Classifies intent, sentiment, and language.
3. `respond` — Generates the final reply using `{{state.persona}}`, `{{state.analysis.intent}}`, `{{state.history_summary}}`, and (if configured) `{{state.llm_context}}`.
4. `update_history` — Appends the latest user and assistant messages while capping stored history at 20 items.

### Sample Test Questions (`conteur-enfant`)

* *"Raconte-moi une histoire d'ours"* → a short, friendly children's story.
* *"Un petit robot dans l'espace"* → a short sci-fi story ending happily.

## 📝 Notes & Troubleshooting

* **Restart After Nodify Edits**: Assets, workflow configuration, global and per-step contexts are loaded on startup and refreshed every `NODIFY_RELOAD_INTERVAL` seconds (60 by default). Use `LOG_LEVEL=DEBUG` to verify the reloaded workflow (`Workflow loaded from Nodify`, `llm_options`, `enable_clear_hist`, `step contexts`, `avatar_user resolved = ...`).
* **Clear History Button Not Showing**: Confirm `llm_config` is passed in `app/main.py` (`chat_ui`), `"enable_clear_history"` is rendered in `<script id="bot-config">` in `app/templates/index.html`, the browser is connected to the active Uvicorn port/URL with a hard refresh (`Ctrl + F5`), and the loaded Nodify JS asset toggles `#clear-history-btn` visibility when `enable_clear_history` is `true`.
* **`uvicorn: command not found`**: Use `python -m uvicorn app.main:app --reload --port 8002` instead of the bare `uvicorn` command.
* **`venv/bin/activate: No such file or directory` (Windows)**: The activation script is at `venv/Scripts/activate` under Git Bash, `venv\Scripts\activate.bat` under cmd, and `venv\Scripts\Activate.ps1` under PowerShell.
* **Context polluting technical steps**: If `summarize_history` or `analyze` produce nonsense (e.g. the LLM talks about stories instead of summarizing), it means a domain context is being injected into them. Either:
* remove the global `llm_context_code` from `assets`, or
* declare `context_code` only on the steps that need it (`respond`), or
* remove `{{state.llm_context}}` from the offending step's `context`.


* **Scripts `run(state)` vs `run(state, output)**`: `_execute_script` calls `run(state, output)` when the step has an LLM output, and falls back to `run(state)` on `TypeError`. To avoid relying on this fallback, always declare scripts as `def run(state, output=None):`.
* **Bot name / avatar not updating live**: The page polls `GET /meta` every 15 s. Check the browser Network tab for `/meta` (expect `200`) and verify the server logs show the refreshed workflow with the new `bot display name` and `avatar_user resolved`.
* **User avatar not shown**: Ensure `assets.avatar_user_code` is set in the same workflow content that `NODIFY_WORKFLOW_CODE` points to, and that the referenced picture content is published with a status matching `NODIFY_STATUS` (or leave `NODIFY_STATUS` empty). Test the URL directly: `<nodify-host>/contents/code/<CODE>/file`.
* **Spurious "connection error" after a successful reply**: `/chat/stream` may yield a trailing `error` event when `StopIteration` is raised through `asyncio.to_thread`. The endpoint handles this, and the client ignores `error` events received after a `done` event. If it still appears, verify the client-side handler includes the `if (finalReply == null)` guard.
* **Slow responses & `llm_options**`: Latency is dominated by the LLM provider. Configure `llm_config.llm_options` (such as `num_predict` and `temperature`) in the workflow, use a local endpoint (`http://localhost:11434`) when appropriate, or pick a smaller/faster model.
* **Accessing Host Services from Docker**: When running Ollama on the host machine, use `[http://host.docker.internal:11434](http://host.docker.internal:11434)` and ensure `extra_hosts` / `--add-host=host.docker.internal:host-gateway` is configured.
* **Client History Storage**: Conversation history is stored in `localStorage` under the stable key `nodify_chat_history_v1` and can be cleared via the clear-history button (when enabled) or from the browser's developer tools.
