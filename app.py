"""Sudarshan Streamlit chat UI."""

from __future__ import annotations

import contextlib
import io

import streamlit as st

from sudarshan.config import load_config, save_config
from sudarshan.skill_manager import create_skill_skeleton, load_skills, summarize_skills
from sudarshan.supervisor import run_supervisor


def main() -> None:
    st.set_page_config(page_title="Sudarshan", page_icon="S", layout="wide")
    st.title("Sudarshan")
    st.caption(
        "Multi-agent chat assistant powered by free LLM providers and isolated skills."
    )

    config = load_config()
    llm_config = config.get("llm", {})
    all_skills, _ = load_skills(include_disabled=True, config=config)
    active_skills = [skill for skill in all_skills if skill.get("enabled", True)]
    ui_config = config.get("ui", {})
    supervisor_config = config.get("supervisor", {})
    skills_config = config.get("skills", {})

    # ---- Initialize session state defaults for provider/model ----
    if "provider" not in st.session_state:
        st.session_state.provider = llm_config.get("provider", "gemini")
    if "model" not in st.session_state:
        st.session_state.model = llm_config.get("model", "gemini-1.5-flash")

    with st.sidebar:
        st.header("Runtime")

        # Provider selection – persisted in session_state via key
        provider_options = ["gemini", "ollama"]
        current_provider_idx = (
            provider_options.index(st.session_state.provider)
            if st.session_state.provider in provider_options
            else 0
        )
        provider = st.selectbox(
            "Provider",
            provider_options,
            index=current_provider_idx,
            key="provider",
        )

        # Model selection – persisted in session_state via key
        model = st.text_input("Model", key="model")

        show_trace = st.checkbox(
            "Show agent/skill trace",
            value=bool(ui_config.get("show_trace", False)),
        )
        supervisor_prompt = st.text_area(
            "Supervisor prompt",
            value=supervisor_config.get("system_prompt", ""),
            height=180,
        )

        if st.button("Save runtime defaults"):
            config.setdefault("llm", {})["provider"] = provider
            config.setdefault("llm", {})["model"] = model
            config.setdefault("ui", {})["show_trace"] = show_trace
            config.setdefault("supervisor", {})["system_prompt"] = supervisor_prompt
            save_config(config)
            st.success("Saved settings.")

        st.header("Discovered skills")
        if all_skills:
            disabled = st.multiselect(
                "Disabled skills",
                options=[skill["name"] for skill in all_skills],
                default=skills_config.get("disabled", []),
            )
            if st.button("Save skill settings"):
                config.setdefault("skills", {})["enabled"] = skills_config.get(
                    "enabled", ["*"]
                )
                config.setdefault("skills", {})["disabled"] = sorted(disabled)
                save_config(config)
                st.success("Saved skill settings.")
                st.rerun()

            st.caption(f"{len(active_skills)} active / {len(all_skills)} discovered")
            st.json(summarize_skills(all_skills), expanded=False)
        else:
            st.info("No skills found.")

        with st.expander("Add skill skeleton"):
            new_skill_name = st.text_input(
                "New skill name", placeholder="my_custom_skill"
            )
            new_skill_description = st.text_input(
                "Description", placeholder="What this skill does"
            )
            new_skill_category = st.text_input("Category", value="custom")
            if st.button("Create skill skeleton"):
                try:
                    create_skill_skeleton(
                        new_skill_name, new_skill_description, new_skill_category
                    )
                    st.success(f"Created skill: {new_skill_name}")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        if st.button("Hot reload skills"):
            st.rerun()

        if st.button("Clear chat"):
            st.session_state.messages = []
            st.rerun()

    # ---- Chat message history ----
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_input = st.chat_input("Ask Sudarshan...")
    if not user_input:
        return

    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner("Sudarshan is working..."):
            # Capture stdout for debug/trace display
            debug_buffer = io.StringIO()
            with contextlib.redirect_stdout(debug_buffer):
                result = run_supervisor(
                    user_input,
                    history=st.session_state.messages[:-1],
                    provider=st.session_state.provider,
                    model=st.session_state.model,
                    system_prompt=supervisor_prompt,
                    return_trace=show_trace,
                    debug=show_trace,
                )

        if isinstance(result, dict):
            response_text = result.get("content", "")
            trace = result.get("trace", [])
        else:
            response_text = result
            trace = []

        st.markdown(response_text)

        # Show debug log (captured stdout from agent/supervisor)
        debug_output = debug_buffer.getvalue().strip()
        if show_trace and debug_output:
            with st.expander("Debug log"):
                st.text(debug_output)

        # Show structured trace (skill calls, delegations, results)
        if show_trace and trace:
            with st.expander("Agent/skill trace"):
                st.json(trace)

    st.session_state.messages.append({"role": "assistant", "content": response_text})


if __name__ == "__main__":
    main()
