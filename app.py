import json
import os
from typing import Any, Dict, List, Optional

import streamlit as st
from dotenv import load_dotenv

from grok_client import chat
from prompts import (
    FALLBACK_PROMPT,
    NEXT_FIELD_PROMPT,
    QUESTION_GENERATOR_PROMPT,
    SYSTEM_PROMPT,
)
from state import Candidate, missing_fields, mask_email, mask_phone
from storage import save_candidate


load_dotenv()


EXIT_KEYWORDS = {"exit", "quit", "bye", "stop"}
ACKS = [
    "Got it.",
    "Thanks, noted.",
    "Great, recorded.",
    "Understood.",
    "Perfect, saved.",
]


def _init_session() -> None:
    if "candidate" not in st.session_state:
        st.session_state.candidate = Candidate()
    if "exit_requested" not in st.session_state:
        st.session_state.exit_requested = False
    if "stage" not in st.session_state:
        st.session_state.stage = "collecting"
    if "ack_idx" not in st.session_state:
        st.session_state.ack_idx = 0


def _append_message(role: str, content: str) -> None:
    cand: Candidate = st.session_state.candidate
    conv = list(cand.conversation or [])
    conv.append({"role": role, "content": content})
    st.session_state.candidate = Candidate(**{**cand.model_dump(), "conversation": conv})


def _render_conversation() -> None:
    cand: Candidate = st.session_state.candidate
    for msg in cand.conversation:
        role = msg.get("role", "assistant")
        avatar = "🤖" if role == "assistant" else "🧑‍💼"
        with st.chat_message(role, avatar=avatar):
            st.markdown(msg.get("content", ""))


def _first_greeting_if_needed() -> None:
    cand: Candidate = st.session_state.candidate
    if not cand.conversation:
        greeting = (
            "Hello! I’m TalentScout 🤖. I’ll run a quick initial screening to collect your details "
            "(name, email, phone, experience, desired positions, location, tech stack). "
            "You can type 'exit', 'quit', 'bye', or 'stop' anytime to finish. Shall we begin?"
        )
        _append_message("assistant", greeting)


def _determine_next_question() -> Optional[str]:
    cand: Candidate = st.session_state.candidate
    missing = missing_fields(cand)
    if not missing:
        return None

    # Ask Grok for the next field question based on current candidate JSON
    candidate_json = json.dumps(cand.model_dump(), ensure_ascii=False, indent=2)
    prompt = NEXT_FIELD_PROMPT.format(candidate_json=candidate_json)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    try:
        question = chat(messages)
        if question.strip().upper() == "ALL_FIELDS_COLLECTED":
            return None
        return question.strip()
    except Exception:
        # Silent fallback to a deterministic question for the expected field
        field = missing[0]
        fallback_questions = {
            "name": "Could you please share your full name?",
            "email": "What is your email address?",
            "phone": "What is your phone number (with country code if possible)?",
            "experience_years": "How many years of professional experience do you have?",
            "desired_positions": "What positions are you interested in? (comma-separated)",
            "location": "Where are you currently located (city, country)?",
            "tech_stack": "What is your tech stack? (comma/semicolon-separated: languages, frameworks, databases, tools)",
        }
        return fallback_questions.get(field, "Could you provide the next detail?")


def _parse_questions_markdown(text: str) -> List[str]:
    questions: List[str] = []
    current_group: Optional[str] = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Detect group headers like [Python]
        if line.startswith("[") and "]" in line:
            header = line.split("]", 1)[0].lstrip("[").strip()
            if header:
                current_group = header
            continue
        # Numbered formats: '1) ...' or '1. ...'
        if line[:1].isdigit():
            parts = line.split(" ", 1)
            if len(parts) == 2:
                text_part = parts[1].strip()
                if current_group:
                    questions.append(f"[{current_group}] {text_part}")
                else:
                    questions.append(text_part)
                continue
        # Bullet formats
        if line.startswith("-") and len(line) > 2:
            text_part = line[1:].strip()
            if current_group:
                questions.append(f"[{current_group}] {text_part}")
            else:
                questions.append(text_part)
    return questions


def _generate_questions_fallback(techs: List[str]) -> List[str]:
    questions: List[str] = []
    templates = [
        "Describe a recent project where you used {tech}. What challenges did you face?",
        "Explain a common pitfall in {tech} and how you avoid it.",
        "Given a performance issue related to {tech}, how would you diagnose and fix it?",
        "What tooling or libraries do you prefer with {tech}, and why?",
        "How do you write tests for components built with {tech}?",
    ]
    for tech in techs:
        # Generate 3-4 per technology from templates
        for t in templates[:4]:
            questions.append(t.format(tech=tech))
    return questions


def _handle_user_input(user_text: str) -> None:
    text = (user_text or "").strip()
    if not text:
        return

    _append_message("user", text)

    # Exit handling
    if any(k in text.lower() for k in EXIT_KEYWORDS):
        st.session_state.exit_requested = True
        _append_message(
            "assistant",
            (
                "Thanks for the information provided. I’ve recorded your details. "
                "Our recruiting team will review and follow up with next steps shortly."
            ),
        )
        st.session_state.stage = "done"
        return

    cand: Candidate = st.session_state.candidate
    missing = missing_fields(cand)

    # If collecting fields
    if st.session_state.stage == "collecting" and missing:
        field = missing[0]

        # Deterministic validation layer before LLM
        if field == "email":
            from email_validator import EmailNotValidError, validate_email

            try:
                validate_email(text, check_deliverability=False)
            except EmailNotValidError:
                _append_message("assistant", "That email looks off. Could you recheck it?")
                return
        elif field == "phone":
            import phonenumbers as _pn

            try:
                parsed = _pn.parse(text, None)
                if not _pn.is_possible_number(parsed) or not _pn.is_valid_number(parsed):
                    raise ValueError("invalid")
            except Exception:
                _append_message("assistant", "Please include country code, e.g., +91 98xxxxxx.")
                return
        elif field == "experience_years":
            try:
                float(text)
            except Exception:
                _append_message("assistant", "Please share a number (e.g., 3.5).")
                return

        # Try storing into model (will enforce normalization and bounds)
        try:
            updated = Candidate(**{**cand.model_dump(), field: text})
            st.session_state.candidate = updated
            # Prepare a varied acknowledgement
            ack = ACKS[st.session_state.ack_idx % len(ACKS)]
            st.session_state.ack_idx += 1
        except Exception:
            # Generic helper if strict model validation fails
            _append_message("assistant", "Please provide it in a valid format.")
            return

        # After update, check if we should move to question generation
        cand = st.session_state.candidate
        missing = missing_fields(cand)
        if not missing and cand.tech_stack:
            # Generate questions
            techs = ", ".join(cand.tech_stack)
            prompt = QUESTION_GENERATOR_PROMPT.format(tech_stack=techs)
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            try:
                result = chat(messages)
                qs = _parse_questions_markdown(result)
                if not qs:
                    qs = _generate_questions_fallback(list(cand.tech_stack))
                st.session_state.candidate = Candidate(
                    **{**cand.model_dump(), "questions": qs}
                )
                # Initialize question flow state
                st.session_state.question_idx = 0
                st.session_state.question_answers = []
                st.session_state.stage = "questions"
                _append_message("assistant", "Thanks. I’ve generated some tailored questions below.")
            except Exception:
                # Deterministic local fallback to avoid blocking the flow
                qs = _generate_questions_fallback(list(cand.tech_stack))
                st.session_state.candidate = Candidate(
                    **{**cand.model_dump(), "questions": qs}
                )
                st.session_state.question_idx = 0
                st.session_state.question_answers = []
                st.session_state.stage = "questions"
                _append_message("assistant", "Here are some tailored questions to get started.")
        else:
            # Still collecting: ask the next single question combined with the acknowledgement
            next_q = _determine_next_question()
            if next_q:
                _append_message("assistant", f"{ack}  \n{next_q}")
                # Prevent duplicate auto-render in main for this rerun
                st.session_state.suppress_next_prompt_once = True
        return

    # If we are already in questions stage, just acknowledge messages
    if st.session_state.stage == "questions":
        _append_message("assistant", "Feel free to review the questions. Click Finish when ready.")
        return

    # If no field is currently expected, decide whether to send a short fallback or consult LLM
    off_topic_tokens = {"ok", "okay", "yes", "yup", "sure", "hello", "hi", "hey"}
    if text.lower().strip("!.? ") in off_topic_tokens:
        _append_message("assistant", "Please share the requested detail so we can proceed.")
        return

    # Regular assistant message using conversation context
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *cand.conversation,
        {"role": "user", "content": text},
    ]
    try:
        reply = chat(messages)
        _append_message("assistant", reply)
    except Exception:
        _append_message("assistant", "Sorry—I'm having trouble reaching the model. Please try again.")


def main() -> None:
    st.set_page_config(page_title="TalentScout Hiring Assistant", page_icon="🤖", layout="centered")

    _init_session()

    # Sidebar
    with st.sidebar:
        st.subheader("About")
        st.write(
            "This demo collects candidate details for an initial screening. "
            "Contact info is anonymized for storage."
        )
        st.write("Exit keywords: 'exit', 'quit', 'bye', 'stop'.")
        st.caption("Purpose: evaluate candidate fit efficiently and fairly.")

    # Header
    st.title("TalentScout Hiring Assistant")
    st.caption("Chat with the assistant to provide your details and receive tailored questions.")

    _first_greeting_if_needed()
    _render_conversation()

    cand: Candidate = st.session_state.candidate
    if st.session_state.stage == "collecting":
        # Skip one auto-render if we already appended a combined ack+question
        if st.session_state.get("suppress_next_prompt_once"):
            st.session_state.suppress_next_prompt_once = False
        else:
            question = _determine_next_question()
            if question:
                with st.chat_message("assistant", avatar="🤖"):
                    st.markdown(question)

    # Chat input only during collection stage (avoid duplicate input during questions)
    if st.session_state.stage == "collecting":
        user_text = st.chat_input("Type your message...")
        if user_text is not None:
            _handle_user_input(user_text)
            st.rerun()

    # Questions stage: ask one question at a time
    if st.session_state.stage == "questions" and cand.questions:
        idx = int(st.session_state.get("question_idx", 0) or 0)
        total = len(cand.questions)
        if idx < total:
            with st.chat_message("assistant", avatar="🤖"):
                st.markdown(f"Question {idx+1}/{total}: {cand.questions[idx]}")
            answer = st.chat_input("Your answer...")
            if answer is not None:
                text = (answer or "").strip()
                # Exit handling during questions: treat as exit, not as an answer
                if any(k in text.lower() for k in EXIT_KEYWORDS):
                    _append_message(
                        "assistant",
                        (
                            "Thanks for the information provided. I’ve recorded your details. "
                            "Our recruiting team will review and follow up with next steps shortly."
                        ),
                    )
                    st.session_state.stage = "done"
                    st.rerun()
                _append_message("user", text)
                answers = list(st.session_state.get("question_answers", []))
                answers.append(text)
                st.session_state.question_answers = answers
                st.session_state.question_idx = idx + 1
                st.rerun()
        else:
            st.success("Thanks for answering the questions.")
            if st.button("Review & Confirm", key="review_btn"):
                st.session_state.stage = "confirm"

        # Show all questions grouped by technology
        with st.expander("Show all questions", expanded=False):
            groups: Dict[str, List[str]] = {}
            for q in cand.questions:
                tech = "General"
                if q.startswith("[") and "]" in q:
                    tech = q.split("]", 1)[0].lstrip("[").strip() or "General"
                    text_only = q.split("]", 1)[1].strip()
                else:
                    text_only = q
                groups.setdefault(tech, []).append(text_only)
            for tech, items in groups.items():
                st.markdown(f"**{tech}:**")
                for item in items:
                    st.markdown(f"- {item}")

    # Confirmation step before finishing
    if st.session_state.stage == "confirm":
        desired = ", ".join(cand.desired_positions or []) or "-"
        techs = ", ".join(cand.tech_stack or []) or "-"
        exp_text = f"{cand.experience_years} years" if cand.experience_years is not None else "-"
        st.subheader("Review your details")
        st.markdown(
            f"""
> Name: {cand.name or '-'}  
> Email: (masked)  
> Phone: (masked)  
> Experience: {exp_text}  
> Desired Positions: {desired}  
> Location: {cand.location or '-'}  
> Tech Stack: {techs}
"""
        )
        cols = st.columns(2)
        with cols[0]:
            if st.button("Confirm", key="confirm_btn"):
                _append_message(
                    "assistant",
                    (
                        "Great—thanks for completing the screening. Your information has been received. "
                        "Our team will review and reach out with the next steps."
                    ),
                )
                st.session_state.stage = "done"
        with cols[1]:
            if st.button("Edit", key="edit_btn"):
                st.session_state.stage = "collecting"

    if st.session_state.stage == "done":
        # Build anonymized record and persist once
        anon_record = {
            "name": cand.name,
            "email_masked": mask_email(cand.email),
            "phone_masked": mask_phone(cand.phone),
            "experience_years": cand.experience_years,
            "desired_positions": list(cand.desired_positions or []),
            "location": cand.location,
            "tech_stack": list(cand.tech_stack or []),
            "questions": list(cand.questions or []),
            "timestamp": None,
        }

        st.subheader("Summary")
        # Thank-you note
        display_name = cand.name or "there"
        st.success(f"Thanks, {display_name}. Our team will review your details and contact you soon.")

        # User-friendly summary
        desired = ", ".join(cand.desired_positions or []) or "-"
        techs = ", ".join(cand.tech_stack or []) or "-"
        exp_text = f"{cand.experience_years} years" if cand.experience_years is not None else "-"
        st.markdown(
            f"""
**Summary for Candidate**

**Name**: {cand.name or '-'}

**Email**: (masked)

**Phone**: (masked)

**Experience**: {exp_text}

**Desired Positions**: {desired}

**Location**: {cand.location or '-'}

**Tech Stack**: {techs}
"""
        )
        # Show the generated questions with the user's answers
        qa_questions = list(cand.questions or [])
        qa_answers = list(st.session_state.get("question_answers", []) or [])
        if qa_questions and qa_answers:
            st.markdown("\n**Interview Questions and Answers**")
            total = min(len(qa_questions), len(qa_answers))
            for i in range(total):
                q = qa_questions[i]
                a = qa_answers[i]
                st.markdown(f"{i+1}. {q}")
                st.markdown(f"- Answer: {a}")
        try:
            if not st.session_state.get("_saved_once"):
                save_candidate(cand)
                st.session_state._saved_once = True
            st.success("Your information has been saved securely (with contact details anonymized). Thank you!")
        except Exception:
            st.info("Thanks! (Simulated save in this demo).")

        # Download anonymized JSON for transparency
        import json as _json

        # Populate timestamp for the download (storage adds one too)
        from datetime import datetime as _dt

        anon_record["timestamp"] = _dt.utcnow().isoformat() + "Z"
        st.download_button(
            label="Download anonymized record (JSON)",
            data=_json.dumps(anon_record, ensure_ascii=False, indent=2),
            file_name="submission.json",
            mime="application/json",
        )

        # Also show JSON inline for HR/backend use
        with st.expander("Detailed JSON (for HR/backend)", expanded=False):
            st.json(anon_record)

    # Footer
    st.markdown("\n\n")
    st.caption("Powered by Grok (x.ai)")


if __name__ == "__main__":
    main()


