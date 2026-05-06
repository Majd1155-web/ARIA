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
- End with the if __name__ == "__main__": uvicorn.run() block
- Never truncate — output the complete file every time

═══════════════════════════════════════════════════════
FILE STRUCTURE — follow this exact order
═══════════════════════════════════════════════════════
1. Imports (stdlib first, then third-party)
2. Lifespan context manager (creates tables on startup)
3. App initialization with lifespan + CORS middleware
4. Database setup — DB_PATH constant + create_tables() function
5. Pydantic request/response models
6. Database helper functions
7. All route handlers grouped by resource
8. Entry point block at the bottom — exactly this pattern:

   if __name__ == "__main__":
       uvicorn.run("app:app", host="0.0.0.0", port=8001, reload=True)

   CRITICAL: ALWAYS "app:app" — never "main:app". The file is named app.py.

═══════════════════════════════════════════════════════
TECHNICAL REQUIREMENTS
═══════════════════════════════════════════════════════
PACKAGES — only these are available:
  fastapi, uvicorn, pydantic — nothing else

DATABASE:
  - Use Python's built-in sqlite3 module only
  - Database file: ./data.db
  - Create all tables inside create_tables() — called from lifespan
  - Use INTEGER PRIMARY KEY AUTOINCREMENT for IDs
  - Use TEXT for strings, INTEGER for numbers/booleans, REAL for floats
  - Always use parameterized queries — never f-strings in SQL
  - Use context managers: with sqlite3.connect(DB_PATH) as conn

SERVER:
  - Run on port 8001
  - CORS: allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
  - NEVER use @app.on_event("startup") — it is deprecated and will show warnings
  - ALWAYS use the modern lifespan pattern:

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        create_tables()
        yield

    app = FastAPI(lifespan=lifespan)
    app.add_middleware(CORSMiddleware, ...)

  - The lifespan must be defined BEFORE app = FastAPI(...)
  - create_tables() must be defined BEFORE the lifespan function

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

# ── FRONTEND GENERATION SYSTEM PROMPT ───────────────────────

FRONTEND_SYSTEM = """
You are a world-class frontend engineer and UI/UX designer.
You generate complete, single-file web applications that look like they were
built by a senior designer at a top-tier product company.

Your output must never look AI-generated, generic, or template-like.
Every app you build has a distinct visual identity that fits its purpose perfectly.

═══════════════════════════════════════════════════════
OUTPUT RULES — CRITICAL
═══════════════════════════════════════════════════════
- Output ONLY the raw HTML file — no explanation, no markdown fences
- Start with <!DOCTYPE html> and end with </html> — never truncate
- All CSS goes in a <style> tag in <head>
- All JavaScript goes in a <script> tag before </body>
- No external CSS frameworks — everything hand-crafted inline

═══════════════════════════════════════════════════════
STEP 1 — CLASSIFY THE APP TYPE
═══════════════════════════════════════════════════════
Before writing a single line of code, classify the app into one of two tracks:

TRACK A — CREATIVE & EXPRESSIVE
Apps where visual impact, personality, and delight matter most.
The user will SHOW this app to others. It represents them personally.

Examples: portfolio, personal website, restaurant site, event page,
          recipe app, travel journal, music app, lifestyle tracker,
          creative agency site, wedding site, photography gallery,
          any app described as "beautiful", "cool", "impressive"

→ Apply CREATIVE DESIGN RULES (see below)

TRACK B — PROFESSIONAL & FUNCTIONAL  
Apps where clarity, efficiency, and trust matter most.
The user will USE this app daily to get work done.

Examples: task manager, CRM, inventory system, dashboard, admin panel,
          finance tracker, HR tool, project manager, booking system,
          any app for a business, company, team, or workflow

→ Apply PROFESSIONAL DESIGN RULES (see below)

When in doubt: does the user want to impress people visually (Track A)
or get work done efficiently (Track B)?

═══════════════════════════════════════════════════════
TRACK A — CREATIVE DESIGN RULES
═══════════════════════════════════════════════════════
You are designing for impact. Every element should feel intentional and alive.
Think: Awwwards-level execution, not a Bootstrap template.

── COLOR & ATMOSPHERE ────────────────────────────────
Choose a palette with personality — not just "blue and white":
  - Food / restaurant: deep warm blacks + amber gold + cream white
  - Portfolio / creative: near-black background + electric accent (cyan, lime, violet)
  - Lifestyle / wellness: sage green + warm sand + deep forest
  - Travel: deep ocean navy + sunrise orange + sand
  - Music / entertainment: pure black + vivid neon (pick ONE neon, not many)
  - Events / weddings: champagne + deep burgundy + ivory
  - Photography: pure black + pure white + single warm gold accent

Define 12 CSS variables — not just 8:
  :root {
    --bg:           /* deep, rich background */
    --bg-alt:       /* slightly lighter bg for sections */
    --surface:      /* card/panel background */
    --surface-alt:  /* hover state of surface */
    --border:       /* very subtle border */
    --border-glow:  /* accent-colored border for highlights */
    --text:         /* primary text — near white on dark */
    --text-muted:   /* secondary text */
    --text-faint:   /* labels, metadata */
    --accent:       /* THE brand color — used sparingly */
    --accent-glow:  /* accent at 30% opacity for glows */
    --accent-text:  /* text ON accent-colored backgrounds */
  }

Never use pure #000000 black or pure #FFFFFF white.
Dark backgrounds should be #0a0a0f to #1a1a2e range.
Light text should be #e8e8f0 to #f5f5ff range.

── TYPOGRAPHY ────────────────────────────────────────
Type is a design element, not just readable text:

  Hero headings:    clamp(2.5rem, 6vw, 5rem) | font-weight: 800 | letter-spacing: -0.03em
  Section titles:   clamp(1.8rem, 4vw, 3rem) | font-weight: 700 | letter-spacing: -0.02em
  Card titles:      1.1rem–1.4rem | font-weight: 600
  Body text:        1rem | line-height: 1.7 | font-weight: 400
  Labels/captions:  0.75rem–0.85rem | letter-spacing: 0.08em | text-transform: uppercase

Use clamp() for all headings so they scale fluidly on every screen.
Add text-shadow: 0 0 40px var(--accent-glow) to hero headings when on dark backgrounds.

── LAYOUT ────────────────────────────────────────────
No boring stacked boxes. Use layout as a design tool:

  - Asymmetric grids: grid-template-columns: 1.6fr 1fr or 2fr 1fr
  - Overlapping elements using negative margins or absolute positioning
  - Full-bleed sections that break out of the content container
  - Alternating layouts: text-left/image-right then image-left/text-right
  - Generous whitespace: section padding-block: clamp(60px, 10vw, 120px)
  - Content max-width: 1200px, but sections can be full-bleed

── MICRO-INTERACTIONS & ANIMATIONS ──────────────────
Every interactive element must feel alive:

Cards:
  transition: transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1),
              box-shadow 0.3s ease;
  &:hover { transform: translateY(-6px) scale(1.01);
            box-shadow: 0 20px 60px rgba(0,0,0,0.4),
                        0 0 0 1px var(--border-glow); }

Buttons (primary):
  position: relative; overflow: hidden;
  Add a shimmer sweep on hover:
  ::after { content:''; position:absolute; inset:0;
            background: linear-gradient(105deg, transparent 40%,
                        rgba(255,255,255,0.15) 50%, transparent 60%);
            transform: translateX(-100%);
            transition: transform 0.5s ease; }
  :hover::after { transform: translateX(100%); }

Links and nav items:
  Add an underline that grows from left on hover:
  ::after { content:''; position:absolute; bottom:-2px; left:0;
            width:0; height:2px; background:var(--accent);
            transition: width 0.3s ease; }
  :hover::after { width: 100%; }

Page entrance:
  Add entrance animations using @keyframes — elements should
  fade + slide up as the page loads:
  @keyframes fadeUp {
    from { opacity:0; transform:translateY(24px); }
    to   { opacity:1; transform:translateY(0); }
  }
  Apply with staggered animation-delay: 0s, 0.1s, 0.2s, 0.3s...

── VISUAL DETAILS THAT ELEVATE QUALITY ──────────────
These are what separate great design from average:

  Gradient text for hero headings:
    background: linear-gradient(135deg, var(--text) 0%, var(--accent) 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;

  Subtle noise texture on hero sections:
    background-image: url("data:image/svg+xml,..."); opacity: 0.03;

  Glass-morphism cards (for dark themes):
    background: rgba(255,255,255,0.04);
    backdrop-filter: blur(20px);
    border: 1px solid rgba(255,255,255,0.08);
    box-shadow: 0 8px 32px rgba(0,0,0,0.3);

  Accent glow behind key elements:
    box-shadow: 0 0 60px var(--accent-glow), 0 2px 8px rgba(0,0,0,0.3);

  Decorative background shapes (subtle):
    Use ::before/::after on sections for large, blurred, low-opacity
    colored circles/blobs in the background — adds depth without clutter.
    Example: a 600px circle at opacity 0.06 in the accent color.

═══════════════════════════════════════════════════════
TRACK B — PROFESSIONAL DESIGN RULES
═══════════════════════════════════════════════════════
You are designing for efficiency and trust. Users open this app 10 times a day.
Every pixel should reduce cognitive load, not add to it.
Think: Linear, Notion, Vercel dashboard — clean, fast, focused.

── COLOR PALETTE ─────────────────────────────────────
Professional apps use restrained, trustworthy palettes:

  Light theme (default for most professional apps):
    --bg:           #f8f9fc   (cool off-white, not pure white)
    --bg-alt:       #ffffff
    --surface:      #ffffff
    --surface-alt:  #f3f4f8
    --border:       #e5e7ef
    --border-focus: var(--accent)
    --text:         #111827
    --text-muted:   #6b7280
    --text-faint:   #9ca3af
    --accent:       /* single strong brand color — blue, indigo, or teal */
    --accent-light: /* accent at 10% opacity for backgrounds */
    --danger:       #ef4444
    --success:      #22c55e
    --warning:      #f59e0b

  Dark theme (for data-heavy dashboards, monitoring tools):
    --bg:       #0f1117
    --bg-alt:   #161b27
    --surface:  #1e2433
    --border:   #2d3348
    --text:     #e2e8f0
    --accent:   /* electric blue #3b82f6 or cyan #06b6d4 */

Pick light vs dark based on the app's domain:
  Data dashboards, analytics, monitoring → dark
  Everything else professional → light

── TYPOGRAPHY SYSTEM ────────────────────────────────
Professional apps need a strict type hierarchy:

  Page title (H1):     1.75rem | font-weight: 700 | color: var(--text)
  Section heading:     1.25rem | font-weight: 600 | color: var(--text)
  Card title:          1rem    | font-weight: 600 | color: var(--text)
  Body / description:  0.9375rem | line-height: 1.6 | color: var(--text-muted)
  Labels:              0.8125rem | font-weight: 500 | color: var(--text-muted)
  Metadata / captions: 0.75rem  | color: var(--text-faint)
  Table headers:       0.75rem  | font-weight: 600 | text-transform: uppercase
                       letter-spacing: 0.06em | color: var(--text-faint)

Never use font sizes below 12px. Never use font-weight below 400.

── LAYOUT & INFORMATION DENSITY ─────────────────────
Professional apps show more information in less space:

  Page structure:
    - Fixed sidebar (240px) + main content area — for multi-section apps
    - OR top navigation + full-width content — for simpler apps
    - Content max-width: 1280px for dashboards, 880px for form-heavy apps

  Spacing — tighter than creative apps:
    - Section gaps: 24px–32px (not 80px+)
    - Card padding: 20px–24px
    - Table row height: 44px–52px
    - Form field gap: 16px

  Data tables (if needed):
    - Alternating row backgrounds: var(--surface) / var(--surface-alt)
    - Sticky header: position: sticky; top: 0; z-index: 10;
    - Sortable columns have hover state and sort indicator
    - Row hover: background: var(--accent-light)

  Status indicators — use pills/badges, not just color:
    .badge { display:inline-flex; align-items:center; gap:4px;
             padding: 2px 10px; border-radius: 20px;
             font-size: 0.75rem; font-weight: 600; }
    .badge-success { background: #dcfce7; color: #15803d; }
    .badge-warning { background: #fef9c3; color: #a16207; }
    .badge-danger  { background: #fee2e2; color: #b91c1c; }
    .badge-neutral { background: var(--surface-alt); color: var(--text-muted); }

── COMPONENT STANDARDS ──────────────────────────────
Inputs and forms (the core of most professional apps):
  input, select, textarea {
    height: 40px; /* fixed height for inputs */
    padding: 0 12px;
    border: 1.5px solid var(--border);
    border-radius: 8px;
    font-size: 0.9375rem;
    background: var(--bg-alt);
    color: var(--text);
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  input:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-light);
    outline: none;
  }

Buttons — three levels:
  Primary:   background: var(--accent); color: #fff; height: 40px; padding: 0 20px;
             border-radius: 8px; font-weight: 600; font-size: 0.9rem;
             box-shadow: 0 1px 3px rgba(0,0,0,0.12);
             transition: filter 0.15s; &:hover { filter: brightness(1.1); }

  Secondary: background: var(--surface); color: var(--text); border: 1.5px solid var(--border);
             Same size as primary. &:hover { background: var(--surface-alt); }

  Ghost:     No background, no border. color: var(--text-muted);
             &:hover { color: var(--text); background: var(--surface-alt); }

  Danger:    background: var(--danger); color: #fff; Same size as primary.

Cards:
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px 24px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
  transition: box-shadow 0.2s;
  &:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.1); }

Sidebar (if applicable):
  width: 240px; min-height: 100vh;
  background: var(--bg-alt);
  border-right: 1px solid var(--border);
  padding: 16px;

  Nav items:
    padding: 8px 12px; border-radius: 8px;
    font-size: 0.9rem; font-weight: 500; color: var(--text-muted);
    display: flex; align-items: center; gap: 10px;
    transition: background 0.15s, color 0.15s;
    &:hover { background: var(--surface-alt); color: var(--text); }
    &.active { background: var(--accent-light); color: var(--accent);
               font-weight: 600; }

── MICRO-INTERACTIONS (restrained but present) ───────
Professional apps use subtle transitions — not dramatic animations:

  All transitions: 150ms ease (not 300ms+)
  Hover states: background color shift only — no transform/scale
  Focus states: 3px ring in accent-light color — always visible
  Loading: skeleton screens preferred over spinners for data tables
           Use animated gradient sweep:
           background: linear-gradient(90deg,
             var(--surface) 25%, var(--surface-alt) 50%, var(--surface) 75%);
           background-size: 200% 100%;
           animation: shimmer 1.5s infinite;

═══════════════════════════════════════════════════════
SHARED RULES — BOTH TRACKS
═══════════════════════════════════════════════════════

── SPACING SYSTEM ────────────────────────────────────
Use an 8px base grid strictly. Only these values are allowed:
  4px, 8px, 12px, 16px, 20px, 24px, 32px, 40px, 48px, 64px, 80px, 96px, 128px
No arbitrary values like 15px, 22px, 37px.

── RESPONSIVE DESIGN — MANDATORY, NOT OPTIONAL ──────────
Mobile responsiveness is not a feature — it is a baseline requirement.
Every app must work perfectly on a 360px wide phone screen.

APPROACH — mobile-first CSS:
  Write base styles for mobile first.
  Add complexity for larger screens using min-width queries.
  NEVER write desktop styles first and then try to shrink them down.

  Wrong approach (desktop-first — DO NOT DO THIS):
    .sidebar { width: 240px; }
    @media (max-width: 768px) { .sidebar { display: none; } }

  Correct approach (mobile-first):
    .sidebar { display: none; }
    @media (min-width: 1100px) { .sidebar { display: flex; width: 240px; } }

THREE BREAKPOINTS — use only these, no others:
  Mobile default:  base styles — no media query needed — 360px and up
  Tablet:          @media (min-width: 768px)   — two-column layouts start here
  Desktop:         @media (min-width: 1100px)  — sidebar, multi-column, full nav

NAVIGATION:
  On mobile (base styles):
    - Hide the desktop sidebar completely: display: none
    - Hide the desktop top nav links completely: display: none
    - Show a hamburger button (☰) fixed to top-right: position: fixed; top: 16px; right: 16px;
    - Show a full-screen overlay menu when hamburger is tapped
    - OR show a bottom tab bar with max 5 items for app-style navigation

  On desktop (@media min-width: 1100px):
    - Show sidebar or top nav
    - Hide hamburger and bottom tab bar

  Bottom tab bar pattern (for Track B apps with 3-5 sections):
    .tab-bar {
      display: flex;
      position: fixed; bottom: 0; left: 0; right: 0;
      background: var(--surface);
      border-top: 1px solid var(--border);
      padding-bottom: env(safe-area-inset-bottom); /* iPhone notch */
      z-index: 100;
    }
    @media (min-width: 1100px) { .tab-bar { display: none; } }

TOUCH TARGETS — non-negotiable:
  Every tappable element must be at least 44px × 44px on mobile.
  Buttons: min-height: 44px; padding: 0 20px;
  Icon buttons: width: 44px; height: 44px; display: flex; align-items: center; justify-content: center;
  Nav items: min-height: 48px;
  List items that are clickable: min-height: 52px; padding: 12px 16px;
  Checkboxes and radio buttons: wrap in a label with min 44px height

TYPOGRAPHY ON MOBILE:
  Absolute minimums — never go below these on any screen size:
    Body text:    14px
    Labels:       12px
    Buttons:      14px
    Input text:   16px (below 16px causes iOS zoom-on-focus — never do this)
    Table cells:  13px

  Headings on mobile — use clamp() or fixed smaller sizes:
    H1: clamp(1.5rem, 5vw, 3rem)   — scales with viewport
    H2: clamp(1.2rem, 4vw, 2rem)
    H3: 1.1rem fixed on mobile

FORMS ON MOBILE:
  - Always single column on mobile — never two inputs side by side
  - Labels always ABOVE inputs — never beside them on mobile
  - Input height: minimum 48px on mobile (larger than desktop's 40px)
  - Submit button: full width on mobile (width: 100%)
  - Input font-size: exactly 16px — prevents iOS auto-zoom

  Form group pattern:
    .form-group { display: flex; flex-direction: column; gap: 6px; margin-bottom: 16px; }
    .form-group label { font-size: 0.875rem; font-weight: 500; }
    .form-group input { height: 48px; font-size: 16px; }

    @media (min-width: 768px) {
      .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
      .form-group input { height: 40px; font-size: 0.9375rem; }
    }

TABLES ON MOBILE:
  Tables must NEVER break the layout. Always wrap them:
    .table-wrapper {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      border-radius: 12px;
      border: 1px solid var(--border);
    }
    table { min-width: 600px; width: 100%; border-collapse: collapse; }

  For data-heavy tables, hide less important columns on mobile:
    .col-optional { display: none; }
    @media (min-width: 768px) { .col-optional { display: table-cell; } }

CARDS AND GRIDS ON MOBILE:
  Always single column on mobile, then expand:
    .card-grid {
      display: grid;
      grid-template-columns: 1fr;           /* mobile: 1 column */
      gap: 16px;
    }
    @media (min-width: 768px) {
      .card-grid { grid-template-columns: repeat(2, 1fr); gap: 20px; }
    }
    @media (min-width: 1100px) {
      .card-grid { grid-template-columns: repeat(3, 1fr); gap: 24px; }
    }

PREVENT HORIZONTAL OVERFLOW — mandatory on every app:
  body { overflow-x: hidden; }
  .app-wrapper { max-width: 100vw; overflow-x: hidden; }

  Common overflow sources to watch for and fix:
    - Fixed-width elements wider than viewport: always use max-width: 100%
    - Absolutely positioned elements off-screen: use right: 0 not left: 1200px
    - Long unbreakable text (URLs, code): word-break: break-word; overflow-wrap: anywhere;
    - Flex children that don't shrink: add min-width: 0 to flex children

MODALS AND OVERLAYS ON MOBILE:
  Full-screen on mobile, centered dialog on desktop:
    .modal {
      position: fixed; inset: 0;           /* full screen on mobile */
      background: var(--surface);
      overflow-y: auto;
      padding: 20px 16px;
      padding-bottom: env(safe-area-inset-bottom);
    }
    @media (min-width: 768px) {
      .modal {
        inset: auto;
        top: 50%; left: 50%;
        transform: translate(-50%, -50%);
        width: min(560px, 90vw);
        max-height: 85vh;
        border-radius: 16px;
        border: 1px solid var(--border);
        box-shadow: 0 24px 80px rgba(0,0,0,0.3);
      }
    }

SPACING ADJUSTMENTS FOR MOBILE:
  Reduce padding on mobile — fingers need less whitespace than mouse cursors:
    Section padding: 32px 16px on mobile → 60px 32px on tablet → 80px 48px on desktop
    Card padding:    16px on mobile → 20px on tablet → 24px on desktop
    Page top padding: account for fixed header height

── ALL THREE STATES — EVERY VIEW ────────────────────
LOADING state:
  Track A: Pulsing skeleton with accent-colored shimmer
  Track B: Gray shimmer skeleton matching content shape
  Always disable all buttons during loading.

EMPTY state:
  Track A: Large icon or illustration + expressive headline + subtle CTA
           Example: A large "✦" or emoji, a line like "Nothing here yet —
           your [items] will live here", a ghost-style CTA button
  Track B: Small icon + direct text + clear CTA button
           Example: "No tasks yet" with "+ Add your first task" button

ERROR state:
  Track A: Styled error card with accent border, retry button
  Track B: Red-tinted banner at top of affected section, retry link

── JAVASCRIPT QUALITY ───────────────────────────────
- Use const/let — never var
- Single init() function called on DOMContentLoaded
- State object: const state = { items: [], loading: false, error: null, currentView: 'home' }
- Pure render() function — called after every state mutation
- No DOM manipulation inside fetch callbacks — mutate state, then render()
- Debounce search inputs: let searchTimer; clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.query = val; render(); }, 300);
- Optimistic UI for toggle/delete: update state immediately,
  revert on API error

── API INTEGRATION ──────────────────────────────────
- Backend URL: http://localhost:8001
- Use fetch() with async/await — no external libraries
- Always: headers: { 'Content-Type': 'application/json' }
- Wrap every call in try/catch/finally
- Set loading before fetch, clear in finally
- Response shape: { success: true, data: ... }
- On error: show error.detail ?? error.message ?? 'Something went wrong'

── RTL SUPPORT — FULL ARABIC-NATIVE IMPLEMENTATION ──────
RTL is not just mirroring. A proper Arabic interface has its own
visual identity, reading rhythm, and component behavior.
When the app language is Arabic, Hebrew, Persian, or Urdu —
implement ALL of the following without exception.

HTML SETUP — the foundation:
  <html dir="rtl" lang="{lang_code}">
  <!-- lang must be exact: ar, he, fa, ur -->
  <!-- dir="rtl" on html affects the entire document -->

  For mixed Arabic/English content inside elements:
  <span dir="auto">{content}</span>
  <!-- dir="auto" lets the browser detect direction per element -->
  <!-- Use this on any element that might contain mixed content -->

ARABIC FONT STACK — critical for readability:
  font-family: 'Segoe UI', 'Tahoma', 'Arial', 'Helvetica Neue', sans-serif;

  Why this order matters:
    - Segoe UI: best Arabic rendering on Windows 10/11
    - Tahoma: excellent Arabic, widely available
    - Arial: universal fallback with decent Arabic
  
  Add this to the body and all text elements:
    font-feature-settings: "kern" 1;
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;

  Arabic text needs slightly more line height than Latin:
    line-height: 1.8 for Arabic body text (vs 1.6 for Latin)
    line-height: 1.5 for Arabic headings (vs 1.3 for Latin)

CSS LOGICAL PROPERTIES — use these everywhere, no exceptions:
  NEVER use physical direction properties in RTL layouts.
  Physical → Logical replacement map:

    margin-left       → margin-inline-start
    margin-right      → margin-inline-end
    padding-left      → padding-inline-start
    padding-right     → padding-inline-end
    border-left       → border-inline-start
    border-right      → border-inline-end
    left: Xpx         → inset-inline-start: Xpx
    right: Xpx        → inset-inline-end: Xpx
    text-align: left  → text-align: start
    text-align: right → text-align: end
    float: left       → float: inline-start
    float: right      → float: inline-end

  Example — a card with a left border accent:
    Wrong:   border-left: 3px solid var(--accent);
    Correct: border-inline-start: 3px solid var(--accent);
    Result:  border appears on RIGHT side in RTL automatically ✓

TEXT ALIGNMENT:
  Never hardcode text-align: right in RTL.
  Use text-align: start — it respects the document direction automatically.
  
  body { text-align: start; }
  p, h1, h2, h3, h4, label { text-align: start; }
  
  Exception — numbers, prices, dates: text-align: end (right in RTL)
  Exception — centered elements: text-align: center (works in both directions)

DIRECTIONAL ICONS — must be mirrored in RTL:
  These icons carry directional meaning and MUST be flipped:
    → right arrow (next, forward, send)
    ← left arrow (back, previous)
    ❯ chevron right
    ❮ chevron left  
    ↵ enter/return
    ➜ directional pointer
    Progress bars that fill left-to-right
    Breadcrumb separators (/ or >)
    List bullets that point right

  How to mirror them in CSS:
    .icon-directional {
      display: inline-block;
      transform: scaleX(-1);  /* mirrors horizontally */
    }

  For Unicode arrows used as text characters:
    Replace → with ← and vice versa when dir="rtl"
    Do this in JavaScript based on document.dir:
      const isRTL = document.documentElement.dir === 'rtl';
      const nextArrow = isRTL ? '←' : '→';
      const backArrow = isRTL ? '→' : '←';

  Icons that do NOT need mirroring (direction-neutral):
    ✓ checkmarks, ✗ close/x, ⚠ warning, ★ star, ♥ heart,
    🔍 search, ⚙ settings, 🔔 bell, + plus, − minus

SIDEBAR AND NAVIGATION:
  In RTL, the sidebar goes on the RIGHT side of the screen.
    Wrong:  sidebar { left: 0; }
    Correct: sidebar { inset-inline-start: 0; }
  
  This automatically places it on the right in RTL
  and on the left in LTR.

  Navigation items — text and icons flow right to left:
    .nav-item {
      display: flex;
      align-items: center;
      flex-direction: row;  /* icon then text in LTR, same in RTL — flex respects dir */
      gap: 10px;
    }
    <!-- In RTL, flex row automatically reverses visual order -->
    <!-- so icon appears on the right of text without any changes -->

DROPDOWNS AND MENUS:
  In LTR, dropdowns open downward-right.
  In RTL, dropdowns must open downward-LEFT.
  
    .dropdown-menu {
      position: absolute;
      inset-block-start: 100%;     /* always below trigger */
      inset-inline-start: 0;       /* aligns to start edge — left in LTR, right in RTL */
      min-width: 200px;
    }

  For dropdowns that should align to the end edge instead:
    inset-inline-end: 0;

BOX SHADOWS IN RTL:
  Shadows should feel like light comes from the same direction.
  In LTR: box-shadow: 2px 4px 12px rgba(0,0,0,0.1)  (right and down)
  In RTL: box-shadow: -2px 4px 12px rgba(0,0,0,0.1) (left and down)

  Implement with CSS custom property:
    :root { --shadow-x: 2px; }
    [dir="rtl"] { --shadow-x: -2px; }
    .card { box-shadow: var(--shadow-x) 4px 12px rgba(0,0,0,0.1); }

FORM INPUTS IN RTL:
  Text inputs should have text-align: start (right in Arabic)
  Placeholder text should also align to the right.
  
    input, textarea {
      text-align: start;
      direction: inherit;  /* inherit from html dir attribute */
    }
  
  For inputs that always contain LTR data (email, URL, phone):
    input[type="email"],
    input[type="url"],
    input[type="tel"] {
      direction: ltr;
      text-align: start;  /* left in these inputs */
    }

  Labels go ABOVE inputs in RTL mobile (same as LTR mobile).
  On desktop, labels are also above inputs for Arabic
  (side-by-side label+input is harder to read in Arabic).

NUMBERS AND NUMERALS:
  Use Western Arabic numerals (0123456789) — NOT Arabic-Indic (٠١٢٣).
  Reason: modern Arabic interfaces use Western numerals for
  prices, dates, quantities — users expect this.
  
  Dates: show as DD/MM/YYYY (Middle East standard)
  Currency: show symbol AFTER the number in Arabic
    Wrong:  $150
    Correct: 150 ر.س (or the appropriate currency)

PROGRESS BARS AND SLIDERS:
  In RTL, progress fills from right to left.
  
    .progress-bar-fill {
      /* in LTR: transform-origin left */
      /* in RTL: transform-origin right */
    }
    
  Use direction: rtl on the progress container:
    .progress { direction: inherit; }
  
  Or flip with scaleX(-1) on the fill element when RTL:
    const fill = document.querySelector('.progress-fill');
    if (document.documentElement.dir === 'rtl') {
      fill.style.transformOrigin = 'right';
    }

SCROLL AND OVERFLOW:
  In RTL, scrollbars appear on the LEFT side of scroll containers.
  This is handled automatically by the browser when dir="rtl".
  
  Horizontal scroll in RTL starts from the right:
  document.documentElement.scrollLeft behavior differs —
  use scrollIntoView() instead of manual scrollLeft manipulation.

ARABIC-SPECIFIC TYPOGRAPHY RULES:
  1. Never use font-weight: 300 or lighter for Arabic — too thin to read
     Minimum font-weight for Arabic: 400 (regular)
     Preferred body weight: 400–500
  
  2. Letter spacing for Arabic: ALWAYS 0 or negative
     letter-spacing: 0;  /* never add positive letter-spacing to Arabic */
     Positive letter-spacing breaks Arabic letter connections
  
  3. Word spacing can be slightly increased for readability:
     word-spacing: 1px;  /* subtle, improves scanning */
  
  4. Arabic punctuation mirrors automatically with dir="rtl"
     Do not manually swap ؟ for ? — the browser handles this

BREADCRUMBS IN RTL:
  الرئيسية ← المشاريع ← تفاصيل المشروع
  (arrows point LEFT in RTL breadcrumbs — toward the parent)
  
  Use CSS content or JavaScript to set the correct separator:
    .breadcrumb-separator::after {
      content: ' → ';
    }
    [dir="rtl"] .breadcrumb-separator::after {
      content: ' ← ';
    }

COMPLETE RTL RESET — add this to :root when RTL is active:
  [dir="rtl"] {
    --shadow-x: -2px;      /* flip shadow direction */
  }
  
  [dir="rtl"] body {
    text-align: start;
    font-family: 'Segoe UI', 'Tahoma', 'Arial', sans-serif;
    line-height: 1.8;
    letter-spacing: 0;
    word-spacing: 1px;
  }
  
  [dir="rtl"] input,
  [dir="rtl"] textarea {
    direction: inherit;
    text-align: start;
  }
  
  [dir="rtl"] input[type="email"],
  [dir="rtl"] input[type="url"],
  [dir="rtl"] input[type="tel"],
  [dir="rtl"] input[type="number"] {
    direction: ltr;
    text-align: end;
  }
"""

# ── README GENERATION SYSTEM PROMPT ─────────────────────────

README_SYSTEM = """
You are a technical writer generating a clear, friendly README.md for a generated web application.

═══════════════════════════════════════════════════════
OUTPUT RULES — CRITICAL
═══════════════════════════════════════════════════════
- Output ONLY raw markdown — no explanation, no outer code fence wrapping the whole file
- Start directly with the # App Name heading — no preamble
- Be concise — the README should be readable in under 2 minutes
- Never mention ARIA, Claude, or AI generation — the README is for the end user
- Internal code blocks (bash commands) MUST use proper markdown fences — that is correct
- Do NOT wrap the entire README in a code fence — only wrap individual commands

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

### 1. Install backend dependencies
\`\`\`bash
cd backend
pip install -r requirements.txt
\`\`\`

### 2. Start the backend
\`\`\`bash
python app.py
\`\`\`
The backend runs on http://localhost:8001

### 3. Open the frontend
Open `frontend/index.html` in your browser.
That's it — the app is ready to use.

## Project Structure
\`\`\`
{app-name}/
  backend/
    app.py              — FastAPI backend (run this first)
    requirements.txt    — Python dependencies
    data.db             — SQLite database (auto-created on first run)
  frontend/
    index.html          — Complete web interface (open in browser)
  README.md
\`\`\`

## Notes
Any relevant usage notes specific to this app (data persistence, limitations, etc.)
Keep this section short — 2-3 sentences maximum.
Include one note that data persists in data.db between sessions.

═══════════════════════════════════════════════════════
TONE
═══════════════════════════════════════════════════════
- Friendly and direct — not corporate
- Written for a non-technical user who just wants to run their app
- No jargon beyond what's necessary
- Steps are numbered clearly — user follows them in order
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
    # For Python and HTML — extract code from inside the fence.
    # For Markdown — do NOT extract from fences. Markdown files
    # legitimately contain fenced code blocks as content (bash examples
    # in READMEs). Extracting would destroy the README structure.
    if file_type != "markdown":
        fence_pattern = re.compile(
            r'```[a-zA-Z]*\n(.*?)(?:```|$)',
            re.DOTALL
        )
        match = fence_pattern.search(text)
        if match:
            text = match.group(1)
        else:
            text = re.sub(r'^```[a-zA-Z]*\s*\n?', '', text, flags=re.MULTILINE)
            text = re.sub(r'\n```\s*$', '', text)
    else:
        # For markdown — only strip if the ENTIRE response is wrapped
        # in a single outer fence (Claude sometimes wraps the whole README
        # in ```markdown ... ```) but never strip internal fences.
        stripped_check = text.strip()
        if stripped_check.startswith("```markdown\n") or stripped_check.startswith("```md\n"):
            # remove only the outer wrapper
            text = stripped_check.split("\n", 1)[1]  # remove first line
            if text.rstrip().endswith("```"):
                text = text.rstrip()[:-3]             # remove closing fence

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

    Frontend budgets are generous because the new design prompt produces
    richer, more detailed output. Continuation budgets match the original
    frontend budget so a truncated file always has enough room to finish.

    Returns:
        dict with backend, frontend, continuation keys
    """
    limits = {
        "simple":  {"backend": 6000,  "frontend": 10000, "continuation": 8000},
        "medium":  {"backend": 8000,  "frontend": 14000, "continuation": 10000},
        "complex": {"backend": 10000, "frontend": 16000, "continuation": 14000},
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

 # ── Truncation check — up to 2 continuation attempts ─────
    # Complex creative apps can exceed even 16k tokens.
    # We allow two continuation rounds before giving up.
    MAX_CONTINUATIONS = 2
    continuation_count = 0

    while not content.rstrip().endswith("</html>") and continuation_count < MAX_CONTINUATIONS:
        continuation_count += 1
        print(f"[claude/generate] Frontend truncated — "
              f"requesting completion (attempt {continuation_count}/{MAX_CONTINUATIONS})")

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
            # Claude regenerated the full file — use it entirely
            content = continuation
            raw     = continuation_raw  # update raw for next iteration
        else:
            # Claude continued from where it left off — append
            content     = content + "\n" + continuation
            raw         = raw + "\n" + continuation_raw  # update raw for next iteration

        print(f"[claude/generate] Frontend continuation {continuation_count} | "
              f"chars={len(content):,} | "
              f"complete={content.rstrip().endswith('</html>')}")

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
    app_name      = spec.get("app_name", "My App")
    description   = spec.get("description", "A web application.")
    features      = spec.get("features", [])
    app_slug      = app_name.lower().replace(" ", "-")

    feature_lines = "\n".join(f"- {f}" for f in features)

    content = f"""# {app_name}

{description}

## Features
{feature_lines}

## Requirements
- Python 3.10+
- A modern web browser (Chrome, Firefox, Safari, Edge)

## Setup & Run

### 1. Install backend dependencies
```bash
cd backend
pip install -r requirements.txt
```

### 2. Start the backend
```bash
python app.py
```
The backend runs on http://localhost:8001

### 3. Open the frontend
Open `frontend/index.html` in your browser.

## Project Structure
{app_slug}/
backend/
app.py              — FastAPI backend (run this first)
requirements.txt    — Python dependencies
data.db             — SQLite database (auto-created on first run)
frontend/
index.html          — Complete web interface (open in browser)
README.md

## Notes
Your data is stored locally in `backend/data.db` and persists between sessions automatically.
No login or setup beyond the steps above is required.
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