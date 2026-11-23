import logging
import re

logger = logging.getLogger(__name__)


class WorkflowEngine:
    """Executes the Nodify workflow steps sequentially."""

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
        """Replaces {{state.key}} or {{state.nested.key}} with actual values from the state."""
        def replacer(match):
            key_path = match.group(1)
            val = self._get_nested_value(state, key_path)
            return str(val) if val is not None else f"{{{{{key_path}}}}}"

        return re.sub(r'\{\{state\.([\w.]+)\}\}', replacer, text)

    def _format_context_items(self, items: list[str]) -> str:
        """Formats a list of context strings into a clean prompt block."""
        if not items:
            return "Aucun contexte complémentaire."
        return "\n".join(f"- {item}" for item in items)

    def _execute_script(self, script: str, state: dict, output: str | None = None) -> dict:
        """Executes Python script_before or script_after."""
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
        """Yields step status events and finally {'type': 'done', 'state': state}."""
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

            yield {
                "type": "step",
                "step": step_name,
                "message": step_label,
            }

            state = self._execute_script(step.get("script_before", ""), state, None)

            context_template = step.get("context", "")
            if context_template:
                prompt = self._replace_placeholders(context_template, state)
                logger.info(f"   Calling LLM for step '{step_name}'...")
                llm_output = self.llm.generate(prompt)
            else:
                llm_output = ""

            state = self._execute_script(step.get("script_after", ""), state, llm_output)

        logger.info("Workflow completed.")
        yield {"type": "done", "state": state}

    def run(self, user_input: str, history: list | None = None) -> dict:
        """Runs the entire workflow and returns the final state."""
        final_state = {}
        for event in self.iter_steps(user_input, history=history):
            if event["type"] == "done":
                final_state = event["state"]
        return final_state