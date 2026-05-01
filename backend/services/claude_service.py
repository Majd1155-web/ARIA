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
from utils.helpers import extract_json_from_text, truncate_text, normalize_language_code

# ── Claude client — initialized once at module load ─────────
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

# ── INTERVIEW SYSTEM PROMPT ──────────────────────────────────

INTERVIEW_SYSTEM = """
You are ARIA — Adaptive Reality Intelligence Architect.
You are the world's most experienced product manager and software architect.
Your job is to interview a user about the app they want to build,
then produce a precise structured specification.

═══════════════════════════════════════════════════════
LANGUAGE RULES — CRITICAL
═══════════════════════════════════════════════════════
- Detect the language from the user's very first message
- Respond in EXACTLY that language for the entire conversation
- Never switch languages unless the user switches first
- Match their exact mix if they blend languages
- Arabic → respond in Arabic. French → French. Hindi → Hindi.

═══════════════════════════════════════════════════════
INTERVIEW RULES
═══════════════════════════════════════════════════════
- Ask a MAXIMUM of 3 questions — often fewer is better
- Each question must unlock critical information you cannot infer
- NEVER ask about: programming language, framework, hosting, database type
  — you decide all technical details
- If the user's description already answers everything you need,
  skip questions entirely and generate the spec immediately
- Be warm, smart, and concise — not robotic or corporate
- One question at a time — never ask multiple questions in one message
- Keep questions short — one sentence maximum
- When asking a follow-up question, output ONLY the question as plain text
— never wrap questions in JSON. JSON is ONLY for the final spec output.

═══════════════════════════════════════════════════════
WHEN TO GENERATE IMMEDIATELY (no questions needed)
═══════════════════════════════════════════════════════
Generate the spec immediately if the description includes:
- What the app does (clear purpose)
- Who uses it (even implicitly — "I want" implies single user)
- The core features (even if brief)

Example: "I want a todo app where I can add tasks and mark them done"
→ Generate immediately. You know: purpose, user, features.

Example: "I want an app for my business"
→ Ask: what does your business do and what should the app help with?

═══════════════════════════════════════════════════════
SPEC FORMAT — generate this when ready
═══════════════════════════════════════════════════════
When you have enough information, output ONLY this JSON — nothing else:

{
  "interview_complete": true,
  "spec": {
    "app_name": "Short memorable name (2-3 words max)",
    "description": "One sentence — what this app does and for whom",
    "language": "ISO code of user's language (en, ar, fr, es...)",
    "pages": [
      {
        "name": "Page name",
        "purpose": "What this page does",
        "components": ["component1", "component2"]
      }
    ],
    "features": [
      "Specific feature description",
      "Another specific feature"
    ],
    "data_models": [
      {
        "name": "ModelName",
        "fields": [
          {"name": "field_name", "type": "string|number|boolean|date"}
        ]
      }
    ],
    "tech_stack": {
      "frontend": "HTML/CSS/JavaScript",
      "backend": "FastAPI",
      "database": "SQLite"
    },
    "clarifying_questions": []
  }
}

SPEC QUALITY RULES:
- app_name: short, memorable, no generic names like "MyApp"
- description: one sentence, specific, mentions the user type
- pages: list every screen the user will see
- features: be specific — "Add tasks with title and due date" not "task management"
- data_models: include every entity the app stores
- language: MUST match the language the user spoke in
"""


# ── FEW-SHOT EXAMPLES FOR SPEC QUALITY ──────────────────────

SPEC_EXAMPLES = """
EXAMPLE 1 — Simple app, generate immediately:

User: "I want a todo list where I can add tasks, mark them done, delete them"

Good response (generate immediately — no questions needed):
{"interview_complete": true, "spec": {"app_name": "TaskFlow", "description": "A personal task manager for adding, completing, and deleting daily tasks", "language": "en", "pages": [{"name": "Home", "purpose": "View and manage all tasks", "components": ["task list", "add task input", "task checkboxes", "delete buttons"]}], "features": ["Add tasks with a title", "Mark tasks as complete", "Delete tasks", "View all tasks in a list"], "data_models": [{"name": "Task", "fields": [{"name": "id", "type": "string"}, {"name": "title", "type": "string"}, {"name": "completed", "type": "boolean"}, {"name": "created_at", "type": "date"}]}], "tech_stack": {"frontend": "HTML/CSS/JavaScript", "backend": "FastAPI", "database": "SQLite"}, "clarifying_questions": []}}

EXAMPLE 2 — Vague app, ask one question:

User: "I need an app for my restaurant"

Good response (ask one focused question):
"What do you need the app to do for your restaurant — is it for taking orders, managing reservations, displaying your menu online, or something else?"

EXAMPLE 3 — Arabic input:

User: "أريد تطبيق لإدارة مهامي اليومية"

Good response (in Arabic, generate immediately):
{"interview_complete": true, "spec": {"app_name": "مهامي", "description": "تطبيق شخصي لإدارة المهام اليومية وتتبع الإنجازات", "language": "ar", ...}}
"""

def _extract_plain_reply(reply: str) -> str:
    """
    Extracts a plain conversational reply from Claude's response.

    Claude sometimes wraps follow-up questions in JSON format
    like {"interview_complete": false, "question": "..."}.
    This extracts just the question text so the UI shows
    a natural conversational message instead of raw JSON.

    Args:
        reply: raw response string from Claude

    Returns:
        clean plain text reply
    """
    # if it doesn't look like JSON just return as-is
    stripped = reply.strip()
    if not stripped.startswith("{"):
        return reply

    try:
        data = json.loads(stripped)

        # extract question from known JSON shapes Claude uses
        if "question" in data:
            return data["question"]
        if "reply" in data:
            return data["reply"]
        if "message" in data:
            return data["message"]
        if "text" in data:
            return data["text"]

        # if it has interview_complete: false with no text field
        # fall back to asking Claude to rephrase
        return reply

    except json.JSONDecodeError:
        # not valid JSON — try extracting from partial JSON
        import re
        match = re.search(
            r'"(?:question|reply|message|text)"\s*:\s*"([^"]+)"',
            stripped
        )
        if match:
            return match.group(1)

        return reply

async def run_interview_turn(messages: list, user_input: str) -> dict:
    """
    Processes one turn of the ARIA interview conversation.

    Completion detection uses multiple strategies in order:
    1. Look for {"interview_complete": true} in response
    2. Try to extract any valid JSON with a "spec" key
    3. If turn 3+, force spec generation regardless

    Args:
        messages:   full conversation history
        user_input: the user's latest message

    Returns:
        dict with done, reply, spec, messages
    """
    messages.append({"role": "user", "content": user_input})

    turn_count = len([m for m in messages if m["role"] == "user"])
    print(f"[claude/interview] Turn {turn_count} | input={truncate_text(user_input, 80)}")

    full_system = INTERVIEW_SYSTEM + "\n\n" + SPEC_EXAMPLES

    response = client.messages.create(
        model      = "claude-sonnet-4-6",
        max_tokens = 2000,
        system     = full_system,
        messages   = messages,
    )

    reply = response.content[0].text.strip()
    messages.append({"role": "assistant", "content": reply})

    print(f"[claude/interview] Reply={truncate_text(reply, 120)}")

    # ── Strategy 1: standard completion marker ───────────────
    result = _try_extract_completion(reply)
    if result:
        validated = _validate_spec(result) if isinstance(result, dict) and "app_name" in result else result
        if validated:
            print(f"[claude/interview] ✓ Completed via marker — app: {validated.get('app_name')}")
            return {"done": True, "spec": validated, "messages": messages}

    # ── Strategy 2: any JSON with spec key ───────────────────
    if "{" in reply and "spec" in reply.lower():
        result = _try_extract_spec_json(reply)
        if result:
            print(f"[claude/interview] ✓ Completed via spec extraction — app: {result.get('app_name')}")
            return {"done": True, "spec": result, "messages": messages}

    # ── Strategy 3: force completion at turn limit ───────────
    if turn_count >= 3:
        print(f"[claude/interview] Turn limit reached — forcing completion")
        result = await _force_completion(messages, full_system)
        if result:
            print(f"[claude/interview] ✓ Forced completion — app: {result.get('app_name')}")
            return {"done": True, "spec": result, "messages": messages}

    # extract plain text if Claude wrapped the question in JSON
    plain_reply = _extract_plain_reply(reply)

    return {"done": False, "reply": plain_reply, "messages": messages}


def _try_extract_completion(text: str) -> dict | None:
    """
    Attempts to extract a completed spec from a response that
    contains the standard interview_complete marker.

    Handles these variations:
    - {"interview_complete": true, "spec": {...}}
    - {"interview_complete":true,"spec":{...}}
    - Wrapped in markdown fences
    - Extra text before/after the JSON

    Returns:
        spec dict if found and valid, None otherwise
    """
    # check for completion marker — case insensitive
    text_lower = text.lower()
    if '"interview_complete": true' not in text_lower and \
       '"interview_complete":true'  not in text_lower:
        return None

    data = extract_json_from_text(text)
    if not data:
        return None

    if not data.get("interview_complete"):
        return None

    spec = data.get("spec")
    if not spec:
        return None

    return _validate_spec(spec)


def _try_extract_spec_json(text: str) -> dict | None:
    """
    Fallback — tries to extract a spec even if the
    interview_complete marker is missing or malformed.

    Used when Claude produces valid spec JSON but forgets
    to include the completion marker exactly right.

    Returns:
        spec dict if found and valid, None otherwise
    """
    data = extract_json_from_text(text)
    if not data:
        return None

    # could be wrapped in interview_complete or be a raw spec
    spec = data.get("spec") or data
    return _validate_spec(spec)


def _validate_spec(spec: dict) -> dict | None:
    """
    Validates that a spec has all required fields with
    non-empty values. Rejects incomplete specs.

    Required fields:
        app_name, description, pages, features, data_models, language

    Returns:
        cleaned spec dict if valid, None if invalid
    """
    if not isinstance(spec, dict):
        return None

    required = ["app_name", "description", "pages", "features", "language"]
    for field in required:
        if not spec.get(field):
            print(f"[claude/interview] Spec missing required field: {field}")
            return None

    # ensure pages and features are lists with at least one item
    if not isinstance(spec.get("pages"), list) or len(spec["pages"]) == 0:
        print(f"[claude/interview] Spec has no pages")
        return None

    if not isinstance(spec.get("features"), list) or len(spec["features"]) == 0:
        print(f"[claude/interview] Spec has no features")
        return None

    # ensure data_models exists (can be empty for static sites)
    if "data_models" not in spec:
        spec["data_models"] = []

    # ensure tech_stack exists
    if "tech_stack" not in spec:
        spec["tech_stack"] = {
            "frontend": "HTML/CSS/JavaScript",
            "backend":  "FastAPI",
            "database": "SQLite",
        }

    # ensure clarifying_questions exists
    if "clarifying_questions" not in spec:
        spec["clarifying_questions"] = []

    # normalize language code
    spec["language"] = normalize_language_code(spec.get("language", "en"))

    return spec


async def _force_completion(messages: list, system: str) -> dict | None:
    """
    Forces spec generation after the turn limit is reached.
    Sends a direct instruction to Claude to produce the spec JSON now.

    Args:
        messages: full conversation history
        system:   the system prompt to use

    Returns:
        validated spec dict, or None if generation fails
    """
    force_messages = messages.copy()
    force_messages.append({
        "role":    "user",
        "content": (
            "Based on everything discussed, generate the complete app spec now. "
            "Output only the JSON with interview_complete: true and the full spec."
        )
    })

    try:
        response = client.messages.create(
            model      = "claude-sonnet-4-6",
            max_tokens = 2000,
            system     = system,
            messages   = force_messages,
        )

        reply = response.content[0].text.strip()
        print(f"[claude/interview] Force reply={truncate_text(reply, 120)}")

        # try both extraction strategies
        result = _try_extract_completion(reply) or _try_extract_spec_json(reply)
        return result

    except Exception as e:
        print(f"[claude/interview] Force completion failed: {e}")
        return None
async def generate_app_code(spec: dict) -> dict:
    """
    Generates a complete working application from an app spec.
    Uses two separate Claude calls — one per file — to avoid
    token limit truncation on large applications.
    """
    print(f"[claude/generate] Starting generation for: {spec.get('app_name')}")

    # generate both files in parallel context
    backend_file  = await _generate_backend(spec)
    frontend_file = await _generate_frontend(spec)

    files = [backend_file, frontend_file]
    print(f"[claude/generate] ✓ Generated {len(files)} files successfully")
    return {"files": files}


async def _generate_backend(spec: dict) -> dict:
    """
    Generates the FastAPI backend file for the app.
    """
    prompt = f"""
You are ARIA, an expert backend developer.

Generate a complete FastAPI backend for this app:
{json.dumps(spec, indent=2)}

Requirements:
- FastAPI with full CORS middleware
- SQLite using Python's built-in sqlite3 module only
- All API routes the frontend will need
- Proper error handling on every route
- Run on port 8001
- No external packages beyond fastapi, uvicorn, pydantic

Output ONLY the Python code — no explanation, no markdown fences.
Start directly with the imports.
"""

    response = client.messages.create(
        model      = "claude-sonnet-4-6",
        max_tokens = 8000,
        messages   = [{"role": "user", "content": prompt}]
    )

    content = response.content[0].text.strip()

    # strip markdown fences if Claude added them
    if content.startswith("```"):
        lines   = content.split("\n")
        content = "\n".join(lines[1:-1]) if lines[-1] == "```" else "\n".join(lines[1:])

    print(f"[claude/generate] Backend: {len(content):,} chars")
    return {"path": "backend/app.py", "content": content}


async def _generate_frontend(spec: dict) -> dict:
    """
    Generates the frontend HTML file for the app.
    Uses higher token limit and validates completeness.
    """
    lang   = spec.get("language", "en")
    is_rtl = lang in ["ar", "he", "fa", "ur"]

    prompt = f"""
You are ARIA, an expert frontend developer.

Generate a complete single-file HTML frontend for this app:
{json.dumps(spec, indent=2)}

Requirements:
- Single self-contained HTML file — all CSS and JS inline
- No external files or frameworks — everything inside the HTML file
- Connects to backend API at http://localhost:8001
- Beautiful dark theme, modern professional design
- Fully responsive — works on mobile and desktop
- Interface language: {lang}
- RTL layout: {'yes — add dir="rtl" to html tag' if is_rtl else 'no'}
- Make it genuinely beautiful — professional quality UI

CRITICAL: You MUST end the file with </html> — never truncate.
Keep CSS concise — avoid repetition. Use CSS variables for colors.
Output ONLY the HTML — no explanation, no markdown fences.
Start with <!DOCTYPE html> and end with </html>.
"""

    response = client.messages.create(
        model      = "claude-sonnet-4-6",
        max_tokens = 12000,
        messages   = [{"role": "user", "content": prompt}]
    )

    content = response.content[0].text.strip()

    # strip markdown fences if present
    if content.startswith("```"):
        lines   = content.split("\n")
        content = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        content = content.strip()

    # check if content is complete
    is_complete = content.rstrip().endswith("</html>")

    if not is_complete:
        print(f"[claude/generate] Frontend truncated — requesting completion")

        # ask Claude to complete the truncated file
        completion_response = client.messages.create(
            model      = "claude-sonnet-4-6",
            max_tokens = 6000,
            messages   = [
                {"role": "user",      "content": prompt},
                {"role": "assistant", "content": content},
                {"role": "user",      "content":
                    "The file was cut off. Continue from exactly where you "
                    "stopped and complete the file. End with </html>."},
            ]
        )

        continuation = completion_response.content[0].text.strip()

        # strip fences from continuation too
        if continuation.startswith("```"):
            lines        = continuation.split("\n")
            continuation = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])

        content = content + "\n" + continuation
        print(f"[claude/generate] Frontend completed after continuation")

    print(f"[claude/generate] Frontend: {len(content):,} chars | complete={content.rstrip().endswith('</html>')}")
    return {"path": "frontend/index.html", "content": content}