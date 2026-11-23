# Nodify AI Chatbot Integration

A FastAPI-based web application that integrates with **Nodify Headless CMS** and Large Language Models (Ollama, OpenAI, Gemini) so that a single configuration generates a dedicated chatbot—runnable via Docker—with real-time step streaming, domain knowledge context injection, and client-side history persistence.

## 🌟 Key Features

* **Config-Driven Dedicated Chatbots**: Spin up a dedicated chatbot instance purely from configuration (workflow JSON, key-value bindings, assets, and context) without rewriting application code per bot.
* **Docker & Compose Ready**: Runs cleanly in containers via `Dockerfile` and `docker-compose.yml` (exposing port `8000` and loading `.env`), with `host.docker.internal` support when connecting to local services such as Ollama on the host.
* **Recursive Content Embedding (`$content(...)`)**: Nodify contents can embed other contents recursively without depth limits—including JSON workflow steps, domain context lists, and cleanly formatted Python content items (`$content(PYTHON-xxxx)`) used for `script_before` or `script_after`.
* **Key-Value Bindings (`$value(...)`)**: Dynamically resolves configuration values (such as LLM providers, model names, endpoints, and API keys) from key-value settings rather than hardcoding them into the workflow JSON.
* **Localization & Translations (`translate`)**: Supports translating UI texts, prompts, and messages through Nodify translation capabilities so workflows and interfaces can adapt to target languages cleanly.
* **Real-Time Step Streaming**: Streams each workflow step (`summarize_history`, `analyze`, `respond`, `update_history`) over `/chat/stream` so users see live progress updates rather than a static loading indicator.
* **Domain Knowledge Context Injection**: Loads a string array from a Nodify content item (referenced via `llm_context_code`) and injects formatted context (`{{state.llm_context}}`) into LLM prompts separately from conversation history.
* **Client-Side History (`localStorage`)**: Persists conversation history in the browser's `localStorage` and sends it on each request so the backend remains stateless.

## 📦 Nodify CMS & Docker Resources

* **Nodify Headless CMS Repository & Installation Docs**: <https://github.com/AZIRARM/nodify> (refer to the GitHub repository documentation for Nodify installation and setup instructions).
* **Docker Hub (`azirar`)**: <https://hub.docker.com/u/azirar>

## 🏗️ Architecture Overview

```text
+-----------------------------------+
|        Nodify Headless CMS        |
|  (https://github.com/AZIRARM/nodify)
|  - Recursive $content(...) items  |
|    (JSON steps, Python scripts)   |
|  - $value(...) key-value bindings |
|  - translate localization rules   |
|  - Context string arrays          |
+-----------------+-----------------+
                  |
                  | Fetches workflow, nested contents & assets
                  v
+-----------------+-----------------+   HTTP / SSE     +-------------------+
|   Dockerized FastAPI Service      | <--------------> |    Web Browser    |
|  - WorkflowEngine (step runner)   |   (port 8000)    |  (localStorage)   |
|  - LLM Factory (Ollama/OAI/Gem)   |                  +-------------------+
+-----------------+-----------------+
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
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI routes, startup loading & SSE streaming endpoint
│   ├── workflow_engine.py   # Sequential step execution, state & context formatting
│   ├── nodify_client.py     # Client for fetching Nodify contents and assets
│   ├── llm_factory.py       # LLM provider factory (Ollama, OpenAI, Gemini)
│   └── templates/
│       └── index.html       # Chat UI template with localStorage & stream handling
├── Dockerfile               # Python 3.11 slim image running Uvicorn on port 8000
├── docker-compose.yml       # Service definition, port mapping & .env configuration
├── .env                     # Minimal environment variables (Nodify API URL & workflow code)
└── README.md                # Project documentation
```

## ⚙️ Environment Variables (`.env`)

The `.env` file only defines the Nodify base URL and the workflow content code:

```env
NODIFY_API_URL=http://localhost:9080
NODIFY_WORKFLOW_CODE=JSON-AGENTS_IA-1520973945
```

## 🧩 Nodify CMS Concepts

### 1. Config-Driven Dedicated Chatbots

Instead of maintaining separate codebases for each assistant, you configure a dedicated chatbot by pointing `NODIFY_WORKFLOW_CODE` to a workflow definition in Nodify CMS and referencing its assets, persona, steps, and domain context through configuration.

### 2. Infinite Recursive Content Embedding (`$content(...)`)

In Nodify Headless CMS, any content block can reference another content by code using `$content(CONTENT_CODE)`. Because embedding can be nested arbitrarily deep, you can split large workflows into maintainable pieces—such as storing each step object in its own content item and storing cleanly formatted Python logic in a Python-type content item embedded via `$content(PYTHON-xxxx)`.

### 3. Key-Value Resolution (`$value(...)`)

Fields such as `provider`, `model_name`, `ollama_url`, or API keys can use `$value(key_name)` syntax so values are resolved dynamically from key-value pairs rather than written directly inside the JSON document.

### 4. Translations (`translate`)

UI strings, step status labels, and prompt instructions can leverage Nodify's `translate` mechanism to manage multilingual variants centrally without duplicating workflow logic per language.

## 📄 Workflow JSON Configuration Example

Below is an example workflow structure illustrating `$value(...)` bindings, recursive `$content(...)` step references, `$content(PYTHON-xxxx)` script embedding, `ui_texts` step labels, and `{{state.llm_context}}` usage:

```json
{
  "name": "conversational-assistant",
  "assets": {
    "css_code": "STYLE-CHATBOT-UI-001",
    "js_code": "SCRIPT-CHATBOT-UI-001",
    "avatar_code": "PICTURE-CHATBOT-AVATAR-001",
    "llm_context_code": "JSON-CONTEXT-DOMAIN-001"
  },
  "llm_config": {
    "provider": "$value(provider)",
    "model_name": "$value(model_name)",
    "ollama_url": "$value(ollama_url)",
    "openai_api_key": "$value(openai_api_key)",
    "gemini_api_key": "$value(gemini_api_key)"
  },
  "ui_texts": {
    "welcome_message": "Hello! I am your virtual assistant. How can I help you today?",
    "input_placeholder": "Type your message here...",
    "send_button": "Send",
    "loading_text": "Thinking...",
    "error_text": "A connection error occurred.",
    "bot_default_name": "Assistant",
    "no_response_text": "No response generated.",
    "workflow_not_loaded_text": "Workflow not loaded from Nodify.",
    "step_messages": {
      "summarize_history": "Summarizing conversation history into key points...",
      "analyze": "Analyzing your message...",
      "respond": "Drafting a response...",
      "update_history": "Updating local history..."
    }
  },
  "initial_state": {
    "persona": "You are a helpful, friendly, and concise virtual assistant. Never say 'As an AI'.",
    "user_input": "",
    "history": []
  },
  "steps": [
    "$content(JSON-STEP-SUMMARIZE-001)",
    "$content(JSON-STEP-ANALYZE-001)",
    "$content(JSON-STEP-RESPOND-001)",
    "$content(JSON-STEP-UPDATE-HISTORY-001)"
  ]
}
```

### Example Referenced Step (`respond`) Using `$content(PYTHON-xxxx)`

When a step such as `respond` is defined (either inline or via `$content(...)`), `script_after` can reference a cleanly formatted Python content item via `$content(PYTHON-xxxx)` instead of cramming escaped strings inside JSON:

```json
{
  "name": "respond",
  "context": "Write a clear, natural, and helpful response.\n\nRules:\n1. Follow this persona: {{state.persona}}\n2. Account for the detected intent: {{state.analysis.intent}}\n3. Use this conversation summary: {{state.history_summary}}\n4. Use this domain context when relevant:\n{{state.llm_context}}\n5. Keep it concise (3-4 sentences max).\n\nUser: \"{{state.user_input}}\"\nResponse:",
  "script_after": "$content(PYTHON-POSTPROCESS-RESPOND-001)"
}
```

### Example Python Content Item (`PYTHON-POSTPROCESS-RESPOND-001`)

A dedicated Python content item in Nodify can store clean, readable Python code with proper indentation:

```python
def run(state, output):
    reply = (output or "").strip()
    reply = reply.replace("```", "").strip()

    if (reply.startswith('"') and reply.endswith('"')) or (
        reply.startswith("'") and reply.endswith("'")
    ):
        reply = reply[1:-1].strip()

    state["reply"] = reply
    return state
```

## 📚 LLM Context Content Format Example

The content referenced by `llm_context_code` returns a JSON array of strings containing supplementary domain facts (separate from the chat history):

```json
[
  "High-speed trains typically operate between 250 and 320 km/h in commercial service on dedicated tracks.",
  "Electrified rail transport produces very low CO2 emissions per passenger-kilometer compared with many other modes.",
  "Booking tickets in advance often secures lower fares, and arriving at the station 15 to 20 minutes early is recommended."
]
```

At runtime, these items are formatted into a bulleted block and exposed as `{{state.llm_context}}`:

```text
- High-speed trains typically operate between 250 and 320 km/h in commercial service on dedicated tracks.
- Electrified rail transport produces very low CO2 emissions per passenger-kilometer compared with many other modes.
- Booking tickets in advance often secures lower fares, and arriving at the station 15 to 20 minutes early is recommended.
```

## 🚀 Running with Docker

Follow the Nodify installation documentation on <https://github.com/AZIRARM/nodify> (and check Docker images under <https://hub.docker.com/u/azirar>), configure `.env`, and start the chatbot container:

### Using Docker Compose

```bash
docker compose up -d --build
```

### Or Using Docker Directly

```bash
docker build -t nodify-chatbot .
docker run -d -p 8000:8000 --env-file .env --add-host=host.docker.internal:host-gateway nodify-chatbot
```

Open `http://127.0.0.1:8000` in your browser.

### Local Development (Without Docker)

```bash
pip install fastapi uvicorn requests python-dotenv openai google-generativeai pydantic
uvicorn app.main:app --reload --port 8000
```

## 🧪 Testing Workflow Steps & Context

### Step Progression

When you send a message via `/chat/stream`, the UI updates with the configured messages for each step:

1. `summarize_history` — Summarizes prior turns into brief bullet points (or notes there is no prior history).
2. `analyze` — Classifies intent, sentiment, and language.
3. `respond` — Generates the final reply using `{{state.persona}}`, `{{state.analysis.intent}}`, `{{state.history_summary}}`, and `{{state.llm_context}}`.
4. `update_history` — Appends the latest user and assistant messages while capping stored history at 20 items.

### Sample Test Questions (Rail / Train Context)

Using the sample train context array above, try asking:

* **Speed**: *"How fast do high-speed trains travel in commercial service?"* (Expected: around 250 to 320 km/h.)
* **Emissions**: *"Is electrified rail transport low-emission compared to other travel modes?"* (Expected: low CO2 emissions per passenger-kilometer.)
* **Booking & Arrival**: *"When should I arrive at the station and how can I get better fares?"* (Expected: book in advance for lower fares and arrive 15 to 20 minutes before departure.)
* **Combined**: *"Why choose rail and how early should I get to the station?"* (Expected: combines low emissions with station arrival guidance.)

## 📝 Notes & Troubleshooting

* **Restart After Nodify Edits**: Assets, workflow configuration, and context items are loaded on application startup; restart the container or Uvicorn process after updating Nodify content.
* **Accessing Host Services from Docker**: When running Ollama on the host machine, use `http://host.docker.internal:11434` (or your configured host endpoint) and ensure `extra_hosts` / `--add-host=host.docker.internal:host-gateway` is configured as in `docker-compose.yml`.
* **Client History Storage**: Conversation history is stored in `localStorage` under a page-scoped key (`nodify_chat_history_<title>`) and can be cleared from browser storage or via a reset action.