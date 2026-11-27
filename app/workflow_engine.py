import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncGenerator

logger = logging.getLogger(__name__)


class WorkflowEngine:
    def __init__(
        self,
        workflow: dict,
        llm,
        step_messages: dict | None = None,
        context_items: list[str] | None = None,
        step_contexts: dict[str, list[str]] | None = None,
    ):
        self.name = workflow.get("name", "Unknown Bot")
        self.llm_config = workflow.get("llm_config") or {}
        self.initial_state = workflow.get("initial_state", {})
        self.steps = workflow.get("steps", [])
        self.llm = llm
        self.step_messages = step_messages or {}

        # Global context items used as fallback when a step defines no context_code
        self.context_items = [
            str(item).strip()
            for item in (context_items or [])
            if item is not None and str(item).strip()
        ]

        # Step-specific context items resolved during CMS refresh
        self.step_contexts = {
            name: [
                str(item).strip()
                for item in (items or [])
                if item is not None and str(item).strip()
            ]
            for name, items in (step_contexts or {}).items()
        }

        

    def _get_nested_value(self, data: dict, path: str):
        current = data
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current

    def _replace_placeholders(self, text: str, state: dict) -> str:
        def replacer(match):
            key_path = match.group(1)
            val = self._get_nested_value(state, key_path)
            if val is None:
                return f"{{{{{key_path}}}}}"
            if isinstance(val, (dict, list)):
                return json.dumps(val, ensure_ascii=False)
            return str(val)

        return re.sub(r"\{\{state\.([\w.]+)\}\}", replacer, text)

    def _format_context_items(self, items: list[str]) -> str:
        if not items:
            return ""
        return "\n".join(f"- {item}" for item in items)

    def _format_history(self, history: list[dict]) -> str:
        lines = []
        for msg in history:
            if not isinstance(msg, dict):
                continue
            role = msg.get("role", "user")
            content = (msg.get("content") or "").strip()
            if content:
                lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _inject_auto_context(self, prompt: str, state: dict) -> str:
        """Prepend supplementary context and conversation history when not explicitly referenced."""
        prefix_parts = []

        ctx = state.get("llm_context") or ""
        if (
            ctx
            and "{{state.llm_context" not in prompt
            and "{{state.llm_context_items" not in prompt
        ):
            prefix_parts.append("### Supplementary context\n" + ctx)

        hist = self._format_history(state.get("history") or [])
        if hist and "{{state.history" not in prompt:
            prefix_parts.append("### Conversation history\n" + hist)

        if not prefix_parts:
            return prompt
        return "\n\n".join(prefix_parts) + "\n\n### Request\n" + prompt

    def _execute_script(self, script: str, state: dict, output: str | None = None) -> dict:
        if not script or not script.strip():
            return state

        exec_env = {"state": state, "output": output or ""}
        try:
            exec(script, exec_env)
            run_fn = exec_env.get("run")
            if callable(run_fn):
                if output is None:
                    result = run_fn(exec_env["state"])
                else:
                    try:
                        result = run_fn(exec_env["state"], output)
                    except TypeError:
                        result = run_fn(exec_env["state"])
                if isinstance(result, dict):
                    return result
            return exec_env.get("state", state)
        except Exception as e:
            logger.error(f"Script execution error: {e}\nScript:\n{script}")
            return state

    def _apply_step_context(self, step_name: str, state: dict) -> None:
        """Set state['llm_context'] to step-specific context if present, else global context."""
        step_ctx = self.step_contexts.get(step_name)
        if step_ctx is not None:
            state["llm_context_items"] = list(step_ctx)
            state["llm_context"] = self._format_context_items(step_ctx)
        else:
            state["llm_context_items"] = list(self.context_items)
            state["llm_context"] = self._format_context_items(self.context_items)

    def _init_state(self, user_input: str, history: list | None = None) -> dict:
        state = self.initial_state.copy()
        state["user_input"] = user_input
        state["llm_context_items"] = list(self.context_items)
        state["llm_context"] = self._format_context_items(self.context_items)

        if isinstance(history, list):
            state["history"] = [msg for msg in history if isinstance(msg, dict)]
        elif not isinstance(state.get("history"), list):
            state["history"] = []

        return state

    async def aiter_steps_stream(
        self, user_input: str, history: list | None = None
    ) -> AsyncGenerator[dict, None]:
        """Asynchronously execute workflow steps and yield step, chunk, and done events."""
        state = self._init_state(user_input, history=history)
        logger.info("Starting async workflow stream: %s", self.name)

        for step in self.steps:
            step_name = step.get("name", "unnamed_step")
            step_label = self.step_messages.get(step_name) or f"Step: {step_name}..."
            logger.info("-> Executing step: %s", step_name)

            yield {"type": "step", "step": step_name, "message": step_label}

            self._apply_step_context(step_name, state)

            # ---- script_before ----
            script_before = step.get("script_before", "")
            if script_before and script_before.strip():
                logger.debug(
                    "\n----- SCRIPT_BEFORE [%s] -----\n%s\n----- END SCRIPT_BEFORE [%s] -----",
                    step_name,
                    script_before,
                    step_name,
                )
                state = await asyncio.to_thread(self._execute_script, script_before, state, None)
                logger.debug(
                    "\n----- STATE AFTER script_before [%s] -----\n%s\n----- END STATE -----",
                    step_name,
                    json.dumps(
                        {k: v for k, v in state.items() if k != "history"},
                        ensure_ascii=False,
                        default=str,
                        indent=2,
                    ),
                )

            # ---- LLM stream call ----
            context_template = step.get("context", "")
            chunks: list[str] = []
            if context_template:
                prompt = self._replace_placeholders(context_template, state)
                prompt = self._inject_auto_context(prompt, state)
                llm_options = self._get_llm_options(step, state)

                provider = type(self.llm).__name__
                model = getattr(self.llm, "model", "?")
                logger.info(
                    "   Streaming LLM call for step '%s' (provider=%s, model=%s, prompt len=%d, options=%s)",
                    step_name,
                    provider,
                    model,
                    len(prompt),
                    llm_options,
                )
                logger.debug(
                    "\n----- PROMPT [%s] -----\n%s\n----- END PROMPT [%s] -----",
                    step_name,
                    prompt,
                    step_name,
                )

                t0 = time.perf_counter()
                try:
                    async for chunk in self.llm.agenerate_stream(prompt, llm_options=llm_options):
                        if chunk:
                            chunks.append(chunk)
                            yield {"type": "chunk", "step": step_name, "chunk": chunk}
                except Exception as exc:
                    logger.error("   LLM stream failed for step '%s': %s", step_name, exc)
                    error_chunk = "Error generating response."
                    chunks.append(error_chunk)
                    yield {"type": "chunk", "step": step_name, "chunk": error_chunk}

                llm_output = "".join(chunks)
                elapsed = time.perf_counter() - t0
                logger.info(
                    "   LLM stream complete for step '%s' (in %.2fs, output len=%d)",
                    step_name,
                    elapsed,
                    len(llm_output),
                )
                logger.debug(
                    "\n----- LLM OUTPUT [%s] -----\n%s\n----- END LLM OUTPUT [%s] -----",
                    step_name,
                    llm_output,
                    step_name,
                )
            else:
                llm_output = ""
                logger.info("   Step '%s' has no context -> no LLM call", step_name)

            # ---- script_after ----
            script_after = step.get("script_after", "")
            if script_after and script_after.strip():
                logger.debug(
                    "\n----- SCRIPT_AFTER [%s] -----\n%s\n----- END SCRIPT_AFTER [%s] -----",
                    step_name,
                    script_after,
                    step_name,
                )
                state = await asyncio.to_thread(
                    self._execute_script, script_after, state, llm_output
                )
                logger.debug(
                    "\n----- STATE AFTER script_after [%s] -----\n%s\n----- END STATE -----",
                    step_name,
                    json.dumps(
                        {k: v for k, v in state.items() if k != "history"},
                        ensure_ascii=False,
                        default=str,
                        indent=2,
                    ),
                )

        logger.info("Workflow stream completed.")
        yield {"type": "done", "state": state}


    def iter_steps(self, user_input: str, history: list | None = None):
        state = self._init_state(user_input, history=history)
        logger.info(f"Starting workflow: {self.name}")

        for step in self.steps:
            step_name = step.get("name", "unnamed_step")
            step_label = self.step_messages.get(step_name) or f"Step: {step_name}..."
            logger.info(f"-> Executing step: {step_name}")

            yield {"type": "step", "step": step_name, "message": step_label}

            self._apply_step_context(step_name, state)

            script_before = step.get("script_before", "")
            if script_before and script_before.strip():
                state = self._execute_script(script_before, state, None)

            context_template = step.get("context", "")
            if context_template:
                prompt = self._replace_placeholders(context_template, state)
                prompt = self._inject_auto_context(prompt, state)

                provider = type(self.llm).__name__
                model = getattr(self.llm, "model", "?")
                logger.info(
                    f"   LLM call for step '{step_name}' "
                    f"(provider={provider}, model={model}, prompt len={len(prompt)})"
                )

                t0 = time.perf_counter()
                try:
                    llm_output = self.llm.generate(prompt)
                except Exception as exc:
                    logger.error(f"   LLM call failed for step '{step_name}': {exc}")
                    llm_output = ""
                elapsed = time.perf_counter() - t0
                logger.info(
                    f"   LLM done for step '{step_name}' "
                    f"(in {elapsed:.2f}s, output len={len(llm_output or '')})"
                )
            else:
                llm_output = ""
                logger.info(f"   Step '{step_name}' has no context -> no LLM call")

            script_after = step.get("script_after", "")
            if script_after and script_after.strip():
                state = self._execute_script(script_after, state, llm_output)

        logger.info("Workflow completed.")
        yield {"type": "done", "state": state}

    def run(self, user_input: str, history: list | None = None) -> dict:
        final_state = {}
        for event in self.iter_steps(user_input, history=history):
            if event["type"] == "done":
                final_state = event["state"]
        return final_state
    
    # Nouvelle méthode dans WorkflowEngine :
    def _get_llm_options(self, step: dict, state: dict) -> dict | None:
        """Return llm_options dict as-is from llm_config, state, step, or initial_state."""
        for source in (self.llm_config, state, step, self.initial_state):
            if isinstance(source, dict):
                opts = source.get("llm_options")
                if isinstance(opts, dict) and opts:
                    return opts
        return None