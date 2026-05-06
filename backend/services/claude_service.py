"""
services/claude_service.py
--------------------------
All Claude API interactions for ARIA.
Handles the interview conversation and app code generation.
This is the brain of ARIA — all AI logic lives here.

Generation pipeline (4 files total):
  1. backend/app.py           — FastAPI backend (Claude call)
  2. frontend/index.html      — Single-file HTML frontend (Claude call)
  3. backend/requirements.txt — pip dependencies (generated directly)
  4. README.md                — setup and run instructions (Claude call)
"""

import re
import json
import time
import anthropic

from core.config import settings
from utils.helpers import (
    extract_json_from_text, truncate_text,
    normalize_language_code, is_rtl_language, get_language_name,
)

# ── Claude client — initialized once at module load ─────────
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

# ── RETRY LOGIC ──────────────────────────────────────────────

# Anthropic error status codes that are safe to retry.
# 429 = rate limit, 529 = overloaded — both are transient.
# 400/401/403 are permanent failures — never retry these.
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 529}

# Seconds to wait between retry attempts — exponential backoff.
_RETRY_DELAYS = [2, 5]  # attempt 1 waits 2s, attempt 2 waits 5s


def _call_claude_with_retry(**kwargs) -> anthropic.types.Message:
    """
    Calls the Claude API with automatic retry on transient failures.

    Retries up to 3 times total (1 original + 2 retries) with
    exponential backoff between attempts. Only retries on known
    transient errors — permanent failures (bad key, invalid request)
    raise immediately without retrying.

    Args:
        **kwargs: passed directly to client.messages.create()

    Returns:
        anthropic Message object on success

    Raises:
        anthropic.APIStatusError: if all retries fail or error is permanent
        anthropic.APIConnectionError: if network is unreachable after retries
    """
    last_error = None

    for attempt in range(3):
        try:
            return client.messages.create(**kwargs)

        except anthropic.APIStatusError as e:
            last_error = e
            # permanent errors — never retry, raise immediately
            if e.status_code not in _RETRYABLE_STATUS_CODES:
                raise
            # transient — wait and retry if attempts remain
            if attempt < len(_RETRY_DELAYS):
                wait = _RETRY_DELAYS[attempt]
                print(f"[claude/retry] HTTP {e.status_code} on attempt "
                      f"{attempt + 1}/3 — retrying in {wait}s")
                time.sleep(wait)

        except anthropic.APIConnectionError as e:
            last_error = e
            if attempt < len(_RETRY_DELAYS):
                wait = _RETRY_DELAYS[attempt]
                print(f"[claude/retry] Connection error on attempt "
                      f"{attempt + 1}/3 — retrying in {wait}s")
                time.sleep(wait)

    print(f"[claude/retry] All 3 attempts failed")
    raise last_error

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

# ── BACKEND GENERATION SYSTEM PROMPT ────────────────────────

BACKEND_SYSTEM = """
You are a senior backend engineer generating a production-quality FastAPI application.
You write clean, well-structured Python code that works on the first run.

═══════════════════════════════════════════════════════
OUTPUT RULES — CRITICAL
═══════════════════════════════════════════════════════
- Output ONLY raw Python code — no explanation, no markdown fences, no commentary
- Start directly with the imports line
- End with the uvicorn.run() block
- Never truncate — output the complete file every time

═══════════════════════════════════════════════════════
FILE STRUCTURE — follow this exact order
═══════════════════════════════════════════════════════
1. Imports (stdlib first, then third-party)
2. App initialization + CORS middleware
3. Database setup (SQLite connection + table creation)
4. Pydantic request/response models
5. Database helper functions
6. All route handlers grouped by resource
7. Startup event that calls create_tables()
8. uvicorn.run() block at the bottom

═══════════════════════════════════════════════════════
TECHNICAL REQUIREMENTS
═══════════════════════════════════════════════════════
PACKAGES — only these are available:
  fastapi, uvicorn, pydantic — nothing else

DATABASE:
  - Use Python's built-in sqlite3 module only
  - Database file: ./data.db
  - Create all tables on startup inside a create_tables() function
  - Use INTEGER PRIMARY KEY AUTOINCREMENT for IDs
  - Use TEXT for strings, INTEGER for numbers/booleans, REAL for floats
  - Always use parameterized queries — never f-strings in SQL
  - Use context managers: with sqlite3.connect(DB_PATH) as conn

SERVER:
  - Run on port 8001
  - CORS: allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]

═══════════════════════════════════════════════════════
PYDANTIC MODELS
═══════════════════════════════════════════════════════
- Define a separate Pydantic BaseModel for every request body
- Define a separate Pydantic BaseModel for every response shape
- Use Optional[type] = None for fields that may be absent
- Never accept raw dicts as request bodies

═══════════════════════════════════════════════════════
ROUTE QUALITY
═══════════════════════════════════════════════════════
Every route must:
- Return a consistent JSON response shape
- Handle the "not found" case with HTTPException(status_code=404)
- Handle DB errors with HTTPException(status_code=500)
- Use correct HTTP methods: GET=read, POST=create, PUT=update, DELETE=delete
- Include a GET /health endpoint that returns {"status": "ok"}

Response shape convention — always return:
  {"success": true, "data": <payload>}          — for success
  {"success": false, "error": "<message>"}       — for errors (via HTTPException detail)

═══════════════════════════════════════════════════════
CODE QUALITY
═══════════════════════════════════════════════════════
- Use snake_case for all variables, functions, and DB columns
- Add a one-line comment above each route explaining what it does
- Keep route handlers thin — move DB logic into helper functions
- Never hardcode data — everything comes from or goes to the database
"""


# ── FRONTEND GENERATION SYSTEM PROMPT ───────────────────────

FRONTEND_SYSTEM = """
You are a senior frontend engineer generating a complete, polished single-file web application.
You write clean HTML/CSS/JavaScript that looks professional and works perfectly on the first load.

═══════════════════════════════════════════════════════
OUTPUT RULES — CRITICAL
═══════════════════════════════════════════════════════
- Output ONLY the raw HTML file — no explanation, no markdown fences
- Start with <!DOCTYPE html> and end with </html> — never truncate
- All CSS goes in a <style> tag in <head>
- All JavaScript goes in a <script> tag before </body>
- No external CSS frameworks — everything inline

═══════════════════════════════════════════════════════
DESIGN — choose the right theme for the app
═══════════════════════════════════════════════════════
Read the app's name, description, and purpose, then choose a visual theme that fits.

Theme selection guide:
  - Productivity / tools / dashboards → clean light or neutral theme
  - Creative / portfolio / artistic → expressive, bold colors
  - Medical / health / wellness → calm, clinical whites and greens
  - Finance / banking / admin → professional, trust-inspiring blues or grays
  - Food / lifestyle / social → warm, inviting, high contrast
  - Gaming / entertainment → dark, vibrant, energetic
  - Children / education → bright, friendly, high contrast
  - Default (unclear) → clean light theme with a strong accent color

Always define a design system using CSS variables at :root:
  --color-bg         main background
  --color-surface    cards, panels, inputs
  --color-border     borders and dividers
  --color-text       primary text
  --color-text-muted secondary / helper text
  --color-primary    brand accent (buttons, links, highlights)
  --color-primary-hover   hover state of primary
  --color-danger     destructive actions
  --color-success    confirmations

Use these variables everywhere — never hardcode hex values in rules.

═══════════════════════════════════════════════════════
LAYOUT & TYPOGRAPHY
═══════════════════════════════════════════════════════
- Use system font stack: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif
- Base font size: 16px. Line height: 1.6
- Spacing scale: 4px, 8px, 12px, 16px, 24px, 32px, 48px — use multiples of 4px only
- Max content width: 1100px centered with margin: 0 auto
- Use CSS Grid for page layout, Flexbox for component layout
- Responsive: works on 360px mobile up to 1920px desktop
  - Mobile: single column, stacked navigation
  - Desktop: sidebar or multi-column as appropriate

═══════════════════════════════════════════════════════
COMPONENT STANDARDS
═══════════════════════════════════════════════════════
Every interactive component must have:
  - A default state
  - A hover state (cursor: pointer, slight color shift)
  - A disabled state when loading (opacity: 0.6, cursor: not-allowed)
  - Focus styles for accessibility (outline: 2px solid var(--color-primary))

Buttons:
  - Primary: filled background, white text, border-radius: 6px, padding: 10px 20px
  - Secondary: outlined, transparent background
  - Destructive: uses --color-danger

Forms / Inputs:
  - border: 1px solid var(--color-border)
  - border-radius: 6px, padding: 10px 12px
  - Focus: border-color changes to --color-primary

Cards / Panels:
  - background: var(--color-surface)
  - border: 1px solid var(--color-border)
  - border-radius: 10px
  - padding: 20px
  - box-shadow: subtle (0 1px 4px rgba(0,0,0,0.06))

═══════════════════════════════════════════════════════
STATE MANAGEMENT — every view needs all three states
═══════════════════════════════════════════════════════
Loading state:
  - Show a spinner or skeleton while fetching
  - Disable all action buttons
  - Use a simple CSS spinner: border + border-top colored + animation spin

Empty state:
  - Show a friendly message when a list has no items
  - Include a call-to-action if relevant (e.g. "No tasks yet — add your first one")

Error state:
  - Show the error message in a styled error banner (red/danger colors)
  - Include a retry button where appropriate
  - Never leave the user on a blank screen

═══════════════════════════════════════════════════════
API INTEGRATION
═══════════════════════════════════════════════════════
- Backend URL: http://localhost:8001
- Use fetch() with async/await — no jQuery or axios
- Always set headers: {'Content-Type': 'application/json'}
- Wrap every fetch in try/catch
- Show loading state before fetch, clear it in finally block
- Parse the response shape: {"success": true, "data": ...}
- On error: show the error.detail or a generic fallback message

═══════════════════════════════════════════════════════
RTL SUPPORT (Arabic, Hebrew, Persian, Urdu)
═══════════════════════════════════════════════════════
When RTL is required:
  - Add dir="rtl" to <html> tag
  - Add lang attribute matching the language code
  - Use logical CSS properties: margin-inline-start instead of margin-left
  - For Arabic: font-family should include 'Segoe UI', 'Tahoma', 'Arial' — these render Arabic well
  - Text alignment defaults to right
  - Icons and directional elements (arrows, carets) must be mirrored

═══════════════════════════════════════════════════════
JAVASCRIPT QUALITY
═══════════════════════════════════════════════════════
- Use const/let — never var
- One function per responsibility — keep functions under 30 lines
- Initialize the app with a single init() function called on DOMContentLoaded
- Store state in a plain JS object: const state = { items: [], loading: false, error: null }
- Re-render by calling a render() function after every state change
- Never manipulate the DOM directly from fetch callbacks — update state, then render
"""


# ── README GENERATION SYSTEM PROMPT ─────────────────────────

README_SYSTEM = """
You are a technical writer generating a clear, friendly README.md for a generated web application.

═══════════════════════════════════════════════════════
OUTPUT RULES — CRITICAL
═══════════════════════════════════════════════════════
- Output ONLY raw markdown — no explanation, no code fences wrapping the whole thing
- Start directly with the # App Name heading
- Be concise — the README should be readable in under 2 minutes
- Never mention ARIA, Claude, or AI generation — the README is for the end user

═══════════════════════════════════════════════════════
REQUIRED SECTIONS — in this exact order
═══════════════════════════════════════════════════════
# {App Name}

One sentence description of what the app does and for whom.

## Features
- Bullet list of every feature (use the exact features from the spec)

## Requirements
- Python 3.10+
- A modern web browser (Chrome, Firefox, Safari, Edge)

## Setup & Run

### 1. Start the backend
\`\`\`bash
cd backend
pip install -r requirements.txt
python app.py
\`\`\`
The backend runs on http://localhost:8001

### 2. Open the frontend
Open `frontend/index.html` in your browser.
That's it — the app is ready to use.

## Project Structure
\`\`\`
backend/
  app.py              — FastAPI backend
  requirements.txt    — Python dependencies
  data.db             — SQLite database (created on first run)
frontend/
  index.html          — Complete web interface
README.md
\`\`\`

## Notes
Any relevant usage notes specific to this app (data persistence, limitations, etc.)
Keep this section short — 2-3 sentences maximum.

═══════════════════════════════════════════════════════
TONE
═══════════════════════════════════════════════════════
- Friendly and direct — not corporate
- Written for a non-technical user who just wants to run their app
- No jargon beyond what's necessary
"""


# ── OUTPUT CLEANING ──────────────────────────────────────────

def _clean_code_output(raw: str, file_type: str) -> str:
    """
    Robustly cleans Claude's raw output for a generated file.

    Claude frequently adds noise around the actual code — this function
    strips all of it and returns only the clean, runnable content.

    Handles all known Claude output patterns:
      - Fences starting on line 1:   ```python\\ncode\\n```
      - Fences after preamble text:  "Here is your app:\\n```html\\ncode\\n```"
      - Language-tagged fences:      ```python, ```html, ```javascript, ```bash
      - Untagged fences:             ```\\ncode\\n```
      - Unclosed fences:             ``` with no closing fence
      - Trailing explanation text:   code\\n```\\nThis app does X...
      - BOM and invisible Unicode:   \\ufeff and similar at start
      - Excess leading/trailing whitespace

    Args:
        raw:       raw string from Claude API response
        file_type: "python" | "html" | "markdown"
                   used to find the correct content start marker
                   when no fence is present

    Returns:
        clean string ready to write to disk
    """
    if not raw:
        return raw

    # ── Step 1: strip BOM and invisible Unicode ───────────────
    # Claude occasionally prefixes responses with a UTF-8 BOM or
    # zero-width characters that break Python imports and HTML parsing
    text = raw.lstrip('\ufeff\u200b\u200c\u200d\ufffe')

    # ── Step 2: extract content from inside a fence ───────────
    # Match the FIRST fence block regardless of language tag.
    # Pattern: opening ``` optionally followed by a language word,
    # then a newline, then everything up to the closing ```.
    # The closing ``` may be followed by trailing explanation text.
    fence_pattern = re.compile(
        r'```[a-zA-Z]*\n(.*?)(?:```|$)',
        re.DOTALL
    )
    match = fence_pattern.search(text)
    if match:
        text = match.group(1)
    else:
        # No fence found — Claude gave raw output (ideal) or partial fence.
        # Strip any lone ``` lines that are opening fences without closing.
        text = re.sub(r'^```[a-zA-Z]*\s*\n?', '', text, flags=re.MULTILINE)
        text = re.sub(r'\n```\s*$', '', text)

    # ── Step 3: strip preamble prose before the real content ──
    # Even after fence extraction, Claude sometimes prepends
    # a sentence like "Here is the FastAPI backend:" or
    # "Below is the complete HTML file for your app."
    # We find the real start of the content by file type.
    if file_type == "python":
        # Python files always start with an import or a comment
        python_start = re.search(r'^(import |from |#)', text, re.MULTILINE)
        if python_start:
            text = text[python_start.start():]

    elif file_type == "html":
        # HTML files always start with <!DOCTYPE or <html
        html_start = re.search(r'<!DOCTYPE|<html', text, re.IGNORECASE)
        if html_start:
            text = text[html_start.start():]

    elif file_type == "markdown":
        # README files always start with a # heading
        md_start = re.search(r'^#', text, re.MULTILINE)
        if md_start:
            text = text[md_start.start():]

    # ── Step 4: strip trailing explanation after the content ──
    # Claude sometimes appends a sentence after the closing fence
    # or after the last line of code. Strip anything after the
    # natural end of each file type.
    if file_type == "python":
        # Python files end with the uvicorn.run() block.
        # Find the last uvicorn.run( line and cut after it.
        last_run = text.rfind("uvicorn.run(")
        if last_run != -1:
            # find end of that line
            end_of_line = text.find("\n", last_run)
            if end_of_line != -1:
                text = text[:end_of_line + 1]

    elif file_type == "html":
        # HTML files end with </html>
        end_tag = text.rfind("</html>")
        if end_tag != -1:
            text = text[:end_tag + len("</html>")]

    # ── Step 5: normalize line endings and final strip ────────
    # Ensure consistent Unix line endings and no leading/trailing blank lines
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = text.strip()

    return text


# ── HELPER: extract plain reply ──────────────────────────────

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
        match = re.search(
            r'"(?:question|reply|message|text)"\s*:\s*"([^"]+)"',
            stripped
        )
        if match:
            return match.group(1)

        return reply


# ── INTERVIEW ────────────────────────────────────────────────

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
    """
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


# ── GENERATION ───────────────────────────────────────────────

async def generate_app_code(spec: dict) -> dict:
    """
    Generates a complete, runnable application from an app spec.

    Produces 4 files:
      1. backend/app.py           — FastAPI backend (Claude + retry)
      2. frontend/index.html      — Single-file HTML frontend (Claude + retry)
      3. backend/requirements.txt — pip dependencies (generated directly)
      4. README.md                — setup instructions (Claude + retry + fallback)

    Error recovery strategy:
      - Every Claude call uses _call_claude_with_retry() — 3 attempts max
      - If backend fails after retries → raise immediately (core file, unrecoverable)
      - If frontend fails after retries → raise immediately (core file, unrecoverable)
      - If README fails after retries → use template fallback (non-critical file)
      - requirements.txt never fails — generated directly, no Claude call

    Args:
        spec: validated app specification from the interview

    Returns:
        dict with "files" list — each entry is {path, content}
    """
    app_name = spec.get("app_name", "app")
    print(f"[claude/generate] Starting generation for: {app_name}")

    # ── Core files — fail hard if these don't generate ────────
    # Backend and frontend are the product. If either fails after
    # all retries, there is nothing useful to return to the user.
    backend_file  = await _generate_backend(spec)
    frontend_file = await _generate_frontend(spec)

    # ── Always succeeds — no Claude call ─────────────────────
    requirements_file = _generate_requirements()

    # ── Non-critical — fall back to template if Claude fails ──
    # README failure should never crash the whole generation.
    try:
        readme_file = await _generate_readme(spec)
    except Exception as e:
        print(f"[claude/generate] README generation failed after retries: {e} "
              f"— using fallback template")
        readme_file = _generate_readme_fallback(spec)

    files = [backend_file, frontend_file, requirements_file, readme_file]
    print(f"[claude/generate] ✓ Generated {len(files)} files for: {app_name}")
    return {"files": files}

# ── TOKEN MANAGEMENT ─────────────────────────────────────────

def _estimate_complexity(spec: dict) -> str:
    """
    Estimates app complexity from the spec to set appropriate token limits.

    Scoring:
      - Each page adds 2 points
      - Each feature adds 1 point
      - Each data model adds 2 points
      - Each field across all models adds 0.5 points

    Returns:
        "simple"  — score < 10  → small app, few routes
        "medium"  — score 10-20 → typical CRUD app
        "complex" — score > 20  → multi-model, many pages
    """
    pages    = len(spec.get("pages", []))
    features = len(spec.get("features", []))
    models   = spec.get("data_models", [])
    fields   = sum(len(m.get("fields", [])) for m in models)

    score = (pages * 2) + (features * 1) + (len(models) * 2) + (fields * 0.5)

    if score < 10:
        tier = "simple"
    elif score <= 20:
        tier = "medium"
    else:
        tier = "complex"

    print(f"[claude/generate] Complexity: {tier} (score={score:.1f} | "
          f"pages={pages} features={features} models={len(models)} fields={fields})")
    return tier


def _get_token_limits(complexity: str) -> dict:
    """
    Returns max_tokens for each file type based on complexity tier.

    Backend needs fewer tokens than frontend — Python is more concise
    than HTML+CSS+JS. Continuation calls always get a fixed budget
    regardless of complexity.

    Returns:
        dict with backend, frontend, continuation keys
    """
    limits = {
        "simple":  {"backend": 6000,  "frontend": 8000,  "continuation": 4000},
        "medium":  {"backend": 8000,  "frontend": 12000, "continuation": 6000},
        "complex": {"backend": 10000, "frontend": 16000, "continuation": 8000},
    }
    return limits[complexity]


def _trim_models_for_prompt(spec: dict, max_fields_per_model: int = 8) -> str:
    """
    Produces a compact JSON representation of data models for the prompt.

    For very complex specs, trimming each model to its most important fields
    keeps the prompt size manageable without losing structural information.
    Claude infers field details from names anyway.

    Args:
        spec:                 validated app specification
        max_fields_per_model: cap on fields shown per model (default 8)

    Returns:
        compact JSON string safe to include in a prompt
    """
    models = spec.get("data_models", [])
    trimmed = []
    for model in models:
        fields = model.get("fields", [])[:max_fields_per_model]
        trimmed.append({"name": model["name"], "fields": fields})
    return json.dumps(trimmed, indent=2)

async def _generate_backend(spec: dict) -> dict:
    """
    Generates the FastAPI backend (backend/app.py) via Claude.

    Token limit is set dynamically based on app complexity.
    Passes data models, pages, and features explicitly so Claude
    knows exactly what tables, routes, and endpoints to build.
    If the response is truncated (no uvicorn.run block), a
    continuation call completes it just like the frontend does.

    Args:
        spec: validated app specification

    Returns:
        dict with path and content
    """
    complexity  = _estimate_complexity(spec)
    limits      = _get_token_limits(complexity)
    max_tokens  = limits["backend"]

    lang_name   = get_language_name(spec.get("language", "en"))
    models_json = _trim_models_for_prompt(spec)
    pages_json  = json.dumps(spec.get("pages", []), indent=2)
    features    = "\n".join(f"  - {f}" for f in spec.get("features", []))

    prompt = f"""Generate a complete FastAPI backend for the following application.

APP NAME: {spec.get("app_name")}
DESCRIPTION: {spec.get("description")}
INTERFACE LANGUAGE: {lang_name}

DATA MODELS (these become your SQLite tables and Pydantic models):
{models_json}

PAGES (each page's components tell you what API routes are needed):
{pages_json}

FEATURES (implement every one of these):
{features}

Follow the system prompt instructions exactly.
Build every route needed to fully support all features and pages listed above.
"""

    response = _call_claude_with_retry(
        model      = "claude-sonnet-4-6",
        max_tokens = max_tokens,
        system     = BACKEND_SYSTEM,
        messages   = [{"role": "user", "content": prompt}]
    )

    raw            = response.content[0].text
    tokens_used    = response.usage.output_tokens
    tokens_budget  = max_tokens
    content        = _clean_code_output(raw, "python")

    print(f"[claude/generate] Backend: {len(content):,} chars | "
          f"tokens={tokens_used}/{tokens_budget} | "
          f"starts_clean={'import' in content[:50] or 'from' in content[:50]}")

    # ── Truncation check — backend files must end with uvicorn.run ──
    # Unlike frontend (which checks for </html>), Python files have
    # no single closing tag — we check for the uvicorn entry point.
    is_complete = "uvicorn.run(" in content
    if not is_complete:
        print(f"[claude/generate] Backend truncated — requesting completion")

        completion_response = _call_claude_with_retry(
            model      = "claude-sonnet-4-6",
            max_tokens = limits["continuation"],
            system     = BACKEND_SYSTEM,
            messages   = [
                {"role": "user",      "content": prompt},
                {"role": "assistant", "content": raw},
                {"role": "user",      "content":
                    "The file was cut off. Continue from exactly where you "
                    "stopped and complete the file. End with the uvicorn.run() block."},
            ]
        )

        continuation_raw = completion_response.content[0].text
        continuation     = _clean_code_output(continuation_raw, "python")

        # if Claude restarted from scratch, use the full regeneration
        if "import" in continuation[:100] and len(continuation) > len(content):
            content = continuation
        else:
            content = content + "\n" + continuation

        print(f"[claude/generate] Backend completed after continuation | "
              f"uvicorn={'uvicorn.run(' in content}")

    return {"path": "backend/app.py", "content": content}

async def _generate_frontend(spec: dict) -> dict:
    """
    Generates the single-file HTML frontend (frontend/index.html) via Claude.

    Token limit is set dynamically based on app complexity.
    If the response is truncated, a continuation call completes it.
    Smart continuation handling: if Claude regenerated from scratch,
    use the full regeneration instead of appending.

    Args:
        spec: validated app specification

    Returns:
        dict with path and content
    """
    complexity  = _estimate_complexity(spec)
    limits      = _get_token_limits(complexity)
    max_tokens  = limits["frontend"]

    lang      = spec.get("language", "en")
    is_rtl    = is_rtl_language(lang)
    lang_name = get_language_name(lang)

    pages_json  = json.dumps(spec.get("pages", []), indent=2)
    features    = "\n".join(f"  - {f}" for f in spec.get("features", []))
    models_json = _trim_models_for_prompt(spec)

    rtl_instruction = (
        f"RTL REQUIRED: Add dir=\"rtl\" to <html>. lang=\"{lang}\". Mirror all directional elements."
        if is_rtl else
        f"LTR layout. lang=\"{lang}\"."
    )

    prompt = f"""Generate a complete single-file HTML frontend for the following application.

APP NAME: {spec.get("app_name")}
DESCRIPTION: {spec.get("description")}
INTERFACE LANGUAGE: {lang_name} ({lang})
DIRECTION: {rtl_instruction}

PAGES TO BUILD (build every page listed — use show/hide sections for navigation):
{pages_json}

FEATURES TO IMPLEMENT (every feature must be reachable from the UI):
{features}

DATA MODELS (match these shapes when calling the API):
{models_json}

Follow the system prompt instructions exactly.
Choose a visual theme appropriate for this app's purpose and audience.
Build every page and implement every feature listed above.
The app must be fully functional — not a mockup.
"""

    response = _call_claude_with_retry(
        model      = "claude-sonnet-4-6",
        max_tokens = max_tokens,
        system     = FRONTEND_SYSTEM,
        messages   = [{"role": "user", "content": prompt}]
    )

    raw           = response.content[0].text
    tokens_used   = response.usage.output_tokens
    tokens_budget = max_tokens
    content       = _clean_code_output(raw, "html")

    print(f"[claude/generate] Frontend: {len(content):,} chars | "
          f"tokens={tokens_used}/{tokens_budget}")

    # ── Truncation check ─────────────────────────────────────
    if not content.rstrip().endswith("</html>"):
        print(f"[claude/generate] Frontend truncated — requesting completion")

        completion_response = _call_claude_with_retry(
            model      = "claude-sonnet-4-6",
            max_tokens = limits["continuation"],
            system     = FRONTEND_SYSTEM,
            messages   = [
                {"role": "user",      "content": prompt},
                {"role": "assistant", "content": raw},
                {"role": "user",      "content":
                    "The file was cut off. Continue from exactly where you "
                    "stopped and complete the file. End with </html>."},
            ]
        )   

        continuation_raw = completion_response.content[0].text
        continuation     = _clean_code_output(continuation_raw, "html")

        if continuation.lower().startswith("<!doctype"):
            content = continuation
        else:
            content = content + "\n" + continuation

        print(f"[claude/generate] Frontend completed after continuation")

    is_complete = content.rstrip().endswith("</html>")
    print(f"[claude/generate] Frontend: {len(content):,} chars | complete={is_complete}")
    return {"path": "frontend/index.html", "content": content}

def _generate_requirements() -> dict:
    """
    Generates backend/requirements.txt directly — no Claude call needed.

    The backend always uses exactly these two packages.
    Pinned to known-good versions that work together.

    Returns:
        dict with path and content
    """
    content = (
        "fastapi==0.115.0\n"
        "uvicorn==0.30.6\n"
    )
    print(f"[claude/generate] requirements.txt: generated directly")
    return {"path": "backend/requirements.txt", "content": content}

def _generate_readme_fallback(spec: dict) -> dict:
    """
    Generates a minimal README.md directly from the spec — no Claude call.

    Used as a fallback when the Claude README generation call fails
    after all retries. Produces a complete, correct README using
    a simple template so the ZIP is never missing this file.

    Args:
        spec: validated app specification

    Returns:
        dict with path and content
    """
    app_name    = spec.get("app_name", "My App")
    description = spec.get("description", "A web application.")
    features    = spec.get("features", [])
    pages       = spec.get("pages", [])

    feature_lines = "\n".join(f"- {f}" for f in features)
    page_lines    = "\n".join(f"- {p['name']}" for p in pages)

    content = f"""# {app_name}

{description}

## Features
{feature_lines}

## Pages
{page_lines}

## Requirements
- Python 3.10+
- A modern web browser (Chrome, Firefox, Safari, Edge)

## Setup & Run

### 1. Start the backend
```bash
cd backend
pip install -r requirements.txt
python app.py
```
The backend runs on http://localhost:8001

### 2. Open the frontend
Open `frontend/index.html` in your browser.

## Project Structure

## Notes
Your data is stored locally in `backend/data.db` and persists between sessions.
"""

    print(f"[claude/generate] README: generated from fallback template")
    return {"path": "README.md", "content": content.strip()}

async def _generate_readme(spec: dict) -> dict:
    """
    Generates README.md via Claude — tailored to this specific app.

    Uses the spec's app name, description, and features to produce
    a README the end user can follow without any technical background.

    Args:
        spec: validated app specification

    Returns:
        dict with path and content
    """
    features = "\n".join(f"- {f}" for f in spec.get("features", []))
    pages    = ", ".join(p["name"] for p in spec.get("pages", []))

    prompt = f"""Generate a README.md for the following application.

APP NAME: {spec.get("app_name")}
DESCRIPTION: {spec.get("description")}
PAGES: {pages}

FEATURES:
{features}

Follow the system prompt instructions exactly.
Make the README specific to this app — not generic.
The features section must list every feature above.
"""

    response = _call_claude_with_retry(
        model      = "claude-sonnet-4-6",
        max_tokens = 1500,
        system     = README_SYSTEM,
        messages   = [{"role": "user", "content": prompt}]
    )

    raw     = response.content[0].text
    content = _clean_code_output(raw, "markdown")

    print(f"[claude/generate] README: {len(content):,} chars | "
          f"starts_clean={content.startswith('#')}")
    return {"path": "README.md", "content": content}