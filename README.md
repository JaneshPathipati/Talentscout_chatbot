## Project Overview

TalentScout is a Streamlit-based hiring assistant that collects candidate details step by step (name, email, phone, experience, desired positions, location, tech stack), then generates tailored technical questions based on the candidate’s tech stack using Grok (x.ai). The app stores an anonymized local record for transparency and provides a downloadable JSON export.

## Features

- Greeting and clear onboarding with exit keywords
- Stepwise collection of required candidate fields
- Tech stack–driven interview question generation (capped and grouped)
- Context-aware flow and short fallback messages
- Deterministic pre-validation for email, phone, and experience years
- Exit handling: wrap-up + anonymized save + download
- Local anonymized storage (no raw email/phone persisted)

## Architecture

- Streamlit UI: `app.py` (chat UI, flow orchestration, session state)
- Grok client: `grok_client.py` (dotenv, retries, chat wrapper)
- Prompts: `prompts.py` (system and task prompts)
- State: `state.py` (pydantic models, validators, masking, missing_fields)
- Storage: `storage.py` (append anonymized JSON, export CSV)

Session state data flow (simplified):

```
[User] --> [Streamlit chat_input]
            |
            v
       [app.py controller] -- builds messages --> [grok_client.chat]
            |                                      ^
            v                                      |
     updates [st.session_state.candidate] <---------+
            |
            v
   renders [conversation, questions, summary]
            |
            v
     [storage.save_candidate] + [Download JSON]
```

## Setup

1) Create a virtual environment and activate it

```bash
python -m venv .venv
# Windows PowerShell
. .venv\\Scripts\\Activate.ps1
# macOS/Linux
source .venv/bin/activate
```

2) Install dependencies

```bash
pip install -r requirements.txt
```

3) Configure environment

```bash
cp .env.example .env
# set GROK_API_KEY=<your-key>
```

4) Run the app

```bash
streamlit run app.py
```

## Prompt Design

The system and task prompts are designed to keep the assistant focused, collect data reliably, and generate fair technical questions.

SYSTEM_PROMPT (role, tone, and guardrails):

```text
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
```

NEXT_FIELD_PROMPT (determine the next missing field):

```text
Given the candidate profile JSON below, ask only one next question to collect the next missing field
in this order: name, email, phone, experience_years, desired_positions, location, tech_stack.
If all fields are already collected, respond with the single line: 'ALL_FIELDS_COLLECTED'.

Candidate JSON:
{candidate_json}
```

QUESTION_GENERATOR_PROMPT (create grouped questions from tech stack):

```text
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
```

Rationale: The system prompt keeps the assistant goal-aligned; the next-field prompt tightly scopes collection; the question prompt produces concise, practical, and capped interview questions.

## Data Privacy

- Storage is simulated locally for demo purposes (`data.json`, optional CSV export).
- Emails and phone numbers are masked before storage; raw PII is not persisted.
- To delete local data files: remove `data.json` and any exported `data.csv`.

## Deployment (Railway)

- Variables: set `GROK_API_KEY`
- Procfile:

```text
web: streamlit run app.py --server.port=$PORT --server.address=0.0.0.0
```

- Notes: Railway sets the `$PORT`. Streamlit must bind to `0.0.0.0`.

## Optional Enhancements

- Sentiment and tone hints (langdetect + simple rules; or a future model)
- Multilingual support (detect language, optionally translate via LLM)
- UI polish (avatars, theme, better grouping/formatting)
- Performance: cache candidate summaries or pre-generated questions

## Challenges & Solutions

- Balancing strict input validation with LLM creativity: deterministic pre-checks + retryable LLM calls
- Context window limits: concise prompts and capped question counts
- Stable question caps: explicit rules and post-processing parser

## License & Credits

MIT-style license (adjust as needed). Credits: x.ai (Grok), Streamlit, pydantic, email-validator, phonenumbers, langdetect.


