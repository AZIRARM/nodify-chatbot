import json
import logging
import re

logger = logging.getLogger(__name__)


class WorkflowEngine:
    def __init__(
        self,
        workflow: dict,
        llm,
        step_messages: dict | None = None,
        context_items: list[str] | None = None,
    ):
        self.name = workflow.get("name", "Unknown Bot")
        self.initial_state = workflow.get("initial_state", {})
        self.steps = workflow.get("steps", [])
        self.llm = llm
        self.step_messages = step_messages or {}
        self.context_items = [
            str(item).strip()
            for item in (context_items or [])
            if item is not None and str(item).strip()
        ]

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

        return re.sub(r'\{\{state\.([\w.]+)\}\}', replacer, text)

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
        """Préfixe contexte + historique si le template ne les référence pas déjà."""
        prefix_parts = []

        ctx = state.get("llm_context") or ""
        if ctx and "{{state.llm_context" not in prompt and "{{state.llm_context_items" not in prompt:
            prefix_parts.append("### Contexte complémentaire\n" + ctx)

        hist = self._format_history(state.get("history") or [])
        if hist and "{{state.history" not in prompt:
            prefix_parts.append("### Historique de conversation\n" + hist)

        if not prefix_parts:
            return prompt
        return "\n\n".join(prefix_parts) + "\n\n### Demande\n" + prompt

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

    def iter_steps(self, user_input: str, history: list | None = None):
        state = self.initial_state.copy()
        state["user_input"] = user_input
        state["llm_context_items"] = list(self.context_items)
        state["llm_context"] = self._format_context_items(self.context_items)

        if isinstance(history, list):
            state["history"] = [msg for msg in history if isinstance(msg, dict)]
        elif not isinstance(state.get("history"), list):
            state["history"] = []

        logger.info(f"Starting workflow: {self.name}")

        for step in self.steps:
            step_name = step.get("name", "unnamed_step")
            step_label = self.step_messages.get(step_name) or f"Étape : {step_name}..."
            logger.info(f"-> Executing step: {step_name}")

            yield {"type": "step", "step": step_name, "message": step_label}

            state = self._execute_script(step.get("script_before", ""), state, None)

            context_template = step.get("context", "")
            if context_template:
                prompt = self._replace_placeholders(context_template, state)
                prompt = self._inject_auto_context(prompt, state)

                logger.info(
                    f"   LLM call for step '{step_name}' "
                    f"(provider={getattr(self.llm, '__class__', type(self.llm)).__name__}, "
                    f"model={getattr(self.llm, 'model', '?')}, "
                    f"prompt len={len(prompt)})"
                )

                # Log du prompt complet (niveau DEBUG pour ne pas polluer les logs INFO)
                logger.debug(
                    f"\n----- PROMPT [{step_name}] -----\n{prompt}\n----- END PROMPT [{step_name}] -----"
                )

                import time
                t0 = time.perf_counter()
                llm_output = self.llm.generate(prompt)
                elapsed = time.perf_counter() - t0

                logger.info(
                    f"   LLM done for step '{step_name}' "
                    f"(in {elapsed:.2f}s, output len={len(llm_output or '')})"
                )

                # Log de la réponse brute complète (niveau DEBUG)
                logger.debug(
                    f"\n----- LLM OUTPUT [{step_name}] -----\n{llm_output}\n----- END LLM OUTPUT [{step_name}] -----"
                )
            else:
                llm_output = ""
                logger.info(f"   Step '{step_name}' has no context -> no LLM call")

            state = self._execute_script(step.get("script_after", ""), state, llm_output)
        logger.info("Workflow completed.")
        yield {"type": "done", "state": state}

    def run(self, user_input: str, history: list | None = None) -> dict:
        final_state = {}
        for event in self.iter_steps(user_input, history=history):
            if event["type"] == "done":
                final_state = event["state"]
        return final_state