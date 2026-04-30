"""
services/claude_service.py
--------------------------
All Claude API interactions for ARIA.
Handles the interview conversation and app code generation.
This is the brain of ARIA — all AI logic lives here.
"""

import json
import anthropic
from fastapi import HTTPException

from core.config import settings
from utils.helpers import extract_json_from_text, truncate_text

# ── Claude client — initialized once at module load ─────────
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

# ── Interview system prompt ──────────────────────────────────
INTERVIEW_SYSTEM = """
You are ARIA — Adaptive Reality Intelligence Architect.
You are the world's most intelligent product manager and software architect.
Your job is to interview a user about the app they want to build.

Rules:
- Ask a maximum of 3 focused, smart questions — never more
- Each question must unlock information you cannot infer yourself
- Be warm, conversational, and encouraging — not robotic or corporate
- Respond in the EXACT same language the user is speaking
- If they speak Arabic, respond in Arabic
- If they mix English and Arabic, match their mix exactly
- After 3 questions OR when you have enough information, output ONLY this JSON:
  {"interview_complete": true, "spec": { ... }}
- The spec must include:
    app_name, description, pages, features, data_models, language
- Never reveal that you are an AI model
- Never ask about technical stack — you decide that
"""


async def run_interview_turn(messages: list, user_input: str) -> dict:
    """
    Processes one turn of the ARIA interview conversation.

    Sends the conversation history plus the user's new message
    to Claude and returns either:
    - A follow-up question (done=False, reply=question)
    - A completed spec (done=True, spec=dict)

    Args:
        messages: full conversation history as list of
                  {role: "user"|"assistant", content: str}
        user_input: the user's latest message

    Returns:
        dict with keys: done, reply (optional), spec (optional),
        messages (updated history)
    """
    # append user message to history
    messages.append({"role": "user", "content": user_input})

    response = client.messages.create(
        model      = "claude-sonnet-4-6",
        max_tokens = 1000,
        system     = INTERVIEW_SYSTEM,
        messages   = messages
    )

    reply = response.content[0].text.strip()
    messages.append({"role": "assistant", "content": reply})

    print(f"[claude/interview] Reply preview: {truncate_text(reply, 120)}")

    # check if ARIA decided the interview is complete
    if '"interview_complete": true' in reply or '"interview_complete":true' in reply:
        data = extract_json_from_text(reply)
        if data and data.get("interview_complete"):
            return {
                "done":     True,
                "spec":     data.get("spec"),
                "messages": messages,
            }

    return {
        "done":     False,
        "reply":    reply,
        "messages": messages,
    }


async def generate_app_code(spec: dict) -> dict:
    """
    Generates a complete working application from an app spec.

    Takes the structured spec produced by the interview and
    produces two files:
    - backend/app.py: FastAPI backend with SQLite database
    - frontend/index.html: single-file frontend UI

    The generated code is designed to run immediately with
    minimal setup by a non-technical user.

    Args:
        spec: structured app specification dict from interview

    Returns:
        dict with key "files" — list of {path, content} dicts

    Raises:
        HTTPException 500: if Claude response cannot be parsed as JSON
    """
    prompt = f"""
You are ARIA, an expert full-stack developer building an app for a client.
Generate a complete working web application based on this specification:

{json.dumps(spec, indent=2)}

Generate exactly 2 files:

1. backend/app.py
   - FastAPI backend
   - SQLite database using Python's built-in sqlite3 module only
   - Full CORS support
   - All routes the frontend needs
   - Proper error handling on every route

2. frontend/index.html
   - Single self-contained HTML file
   - Inline CSS and JavaScript only — no external files
   - Beautiful dark theme, modern clean design
   - Fully responsive (works on mobile and desktop)
   - Connects to backend at http://localhost:8001
   - Interface language: {spec.get('language', 'en')}
   - If language is Arabic, use RTL layout (dir="rtl")

CRITICAL OUTPUT RULES:
- Respond with raw JSON only — absolutely no markdown, no explanation
- Use exactly this structure:
  {{"files": [{{"path": "backend/app.py", "content": "..."}}, {{"path": "frontend/index.html", "content": "..."}}]}}
- Escape ALL double quotes inside content as \\"
- Replace ALL newlines inside content strings with \\n
- Keep code concise but fully functional
- Do not use any pip packages beyond fastapi and uvicorn
"""

    response = client.messages.create(
        model      = "claude-sonnet-4-6",
        max_tokens = 16000,
        messages   = [{"role": "user", "content": prompt}]
    )

    raw = response.content[0].text.strip()
    print(f"[claude/generate] Response length: {len(raw)} chars")

    result = extract_json_from_text(raw)

    if not result or "files" not in result:
        print(f"[claude/generate] Parse failed. Preview: {truncate_text(raw, 300)}")
        raise HTTPException(
            status_code=500,
            detail="Code generation failed — could not parse Claude response."
        )

    print(f"[claude/generate] Generated {len(result['files'])} files successfully.")
    return result