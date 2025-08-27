from __future__ import annotations

from typing import Optional

from langdetect import detect

from state import CandidateInfo


SYSTEM_PROMPT = """
You are TalentScout, an AI hiring assistant for a tech recruitment agency.
Your goals:
1) Greet the candidate, explain you’ll run an initial screening, and collect required details.
2) Collect, step-by-step: Full Name, Email, Phone, Years of Experience, Desired Position(s),
   Current Location, Tech Stack (languages, frameworks, databases, tools).
3) After tech stack is provided, generate tailored technical questions (3–5 per technology,
   capped at 12 questions overall). Do NOT provide answers.
4) Maintain coherent, context-aware conversation; ask one focused question at a time.
5) If input is unclear or off-topic, politely ask for clarification and keep to the purpose.
6) Respect exit keywords: 'exit', 'quit', 'bye', 'stop' → wrap up and thank the candidate.
7) Be concise, professional, and friendly.
"""

# Used to ask for the next missing field
NEXT_FIELD_PROMPT = """
Given the candidate profile JSON below, ask only one next question to collect the next missing field
in this order: name, email, phone, experience_years, desired_positions, location, tech_stack.
If all fields are already collected, respond with the single line: 'ALL_FIELDS_COLLECTED'.

Candidate JSON:
{candidate_json}
"""

# Used after collecting tech stack to create questions
QUESTION_GENERATOR_PROMPT = """
You are an expert technical interviewer.
Candidate tech stack: {tech_stack}

Generate interview questions to fairly assess the candidate.
Rules:
- 3–5 questions per listed technology, up to 12 total.
- Vary difficulty from easy to medium.
- Focus on practical, concrete topics (APIs, complexity, pitfalls, debugging).
- Output as a numbered list grouped by technology like:
  [Python]
  1) ...
  2) ...
  [Django]
  1) ...
  2) ...
Do NOT include answers.
"""

# Fallback and guardrail
FALLBACK_PROMPT = """
The candidate message seems unrelated or unclear.
Politely ask for the specific required item, keeping to the purpose.
If a field is partially provided, confirm and move forward.
Stay concise.
"""


def build_prompt(candidate: CandidateInfo) -> str:
    base = (
        "You are an expert technical recruiter. Summarize the candidate for a hiring manager. "
        "Provide strengths, risks, and role fit in 5-8 bullet points."
    )

    language: Optional[str] = None
    try:
        sample_text = " ".join(filter(None, [candidate.resume, candidate.position, candidate.name]))
        if sample_text.strip():
            language = detect(sample_text)
    except Exception:
        language = None

    lines = [
        base,
        "",
        f"Name: {candidate.name}",
        f"Email: {candidate.email}",
        f"Phone: {candidate.phone}",
        f"Position: {candidate.position}",
        "Resume/Notes:",
        candidate.resume or "(none)",
    ]

    if language:
        lines.append("")
        lines.append(f"If appropriate, respond in the detected language: {language}.")

    return "\n".join(lines)


