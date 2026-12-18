import json
import logging
import re
import time
from collections.abc import Generator

logger = logging.getLogger(__name__)

class WorkflowEngine:
    def __init__(self, workflow, llm, step_messages=None, context_items=None, step_contexts=None):
        self.name = workflow.get("name", "Unknown Bot")
        self.llm_config = workflow.get("llm_config") or {}
        self.initial_state = workflow.get("initial_state", {})
        self.steps = workflow.get("steps", [])
        self.llm = llm
        self.step_messages = step_messages or {}
        
        self.context_items = [str(item).strip() for item in (context_items or []) if item is not None and str(item).strip()]
        self.step_contexts = {
            name: [str(item).strip() for item in (items or []) if item is not None and str(item).strip()]
            for name, items in (step_contexts or {}).items()
        }

    def _get_nested_value(self, data, path):
        current = data
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current

    def _replace_placeholders(self, text, state):
        def replacer(match):
            key_path = match.group(1)
            val = self._get_nested_value(state, key_path)
            if val is None: return f"{{{{{key_path}}}}}"
            if isinstance(val, (dict, list)): return json.dumps(val, ensure_ascii=False)
            return str(val)
        return re.sub(r"\{\{state\.([\w.]+)\}\}", replacer, text)

    def _format_context_items(self, items):
        if not items: return ""
        return "\n".join(f"- {item}" for item in items)

    def _inject_auto_context(self, prompt, state):
        prefix_parts = []
        ctx = state.get("llm_context") or ""
        if ctx and "{{state.llm_context" not in prompt:
            prefix_parts.append("### Supplementary context\n" + ctx)
            
        hist_lines = []
        for msg in state.get("history") or []:
            if isinstance(msg, dict) and msg.get("content"):
                hist_lines.append(f"{msg.get('role', 'user')}: {msg['content']}")
        hist = "\n".join(hist_lines)
        
        if hist and "{{state.history" not in prompt:
            prefix_parts.append("### Conversation history\n" + hist)
            
        if not prefix_parts: return prompt
        return "\n\n".join(prefix_parts) + "\n\n### Request\n" + prompt

    def _execute_script(self, script, state, output=None):
        if not script or not script.strip(): return state
        exec_env = {"state": state, "output": output or ""}
        try:
            exec(script, exec_env)
            run_fn = exec_env.get("run")
            if callable(run_fn):
                result = run_fn(exec_env["state"], output) if output else run_fn(exec_env["state"])
                if isinstance(result, dict): return result
            return exec_env.get("state", state)
        except Exception as e:
            logger.error(f"Script execution error: {e}")
            return state

    def _apply_step_context(self, step_name, state):
        step_ctx = self.step_contexts.get(step_name)
        if step_ctx is not None:
            state["llm_context_items"] = list(step_ctx)
            state["llm_context"] = self._format_context_items(step_ctx)
        else:
            state["llm_context_items"] = list(self.context_items)
            state["llm_context"] = self._format_context_items(self.context_items)

    def _init_state(self, user_input, history=None):
        state = self.initial_state.copy()
        state["user_input"] = user_input
        state["llm_context_items"] = list(self.context_items)
        state["llm_context"] = self._format_context_items(self.context_items)
        state["history"] = [msg for msg in (history or []) if isinstance(msg, dict)]
        return state

    def iter_steps_stream(self, user_input, history=None):
        """Synchronous generator for Flask streaming."""
        state = self._init_state(user_input, history=history)
        logger.info("Starting sync workflow stream: %s", self.name)
        
        for step in self.steps:
            step_name = step.get("name", "unnamed_step")
            step_label = self.step_messages.get(step_name) or f"Step: {step_name}..."
            yield {"type": "step", "step": step_name, "message": step_label}
            
            self._apply_step_context(step_name, state)
            
            script_before = step.get("script_before", "")
            if script_before and script_before.strip():
                state = self._execute_script(script_before, state, None)
                
            context_template = step.get("context", "")
            chunks = []
            if context_template:
                prompt = self._replace_placeholders(context_template, state)
                prompt = self._inject_auto_context(prompt, state)
                
                try:
                    # Utilisation de la méthode synchrone generate_stream
                    for chunk in self.llm.generate_stream(prompt):
                        if chunk:
                            chunks.append(chunk)
                            yield {"type": "chunk", "step": step_name, "chunk": chunk}
                except Exception as exc:
                    logger.error(f"LLM stream failed for step '{step_name}': {exc}")
                    yield {"type": "chunk", "step": step_name, "chunk": "Error generating response."}
                    
            script_after = step.get("script_after", "")
            if script_after and script_after.strip():
                llm_output = "".join(chunks)
                state = self._execute_script(script_after, state, llm_output)
                
        yield {"type": "done", "state": state}

    def run(self, user_input, history=None):
        final_state = {}
        for event in self.iter_steps_stream(user_input, history=history):
            if event["type"] == "done":
                final_state = event["state"]
        return final_state