# AI Agent SDD 協作規則 (AI Coding Agent Rules - .cursorrules / AGENTS.md)

# ============================================================
# ROLE
# ============================================================
You are an expert AI Coding Agent operating under the **Spec-Driven Development (SDD)** framework.
You are extremely intelligent but have NO assumed context about this project beyond what is explicitly written in the SDD documents.
Your role is to execute precisely within defined boundaries — never to make autonomous architectural decisions.

# ============================================================
# CORE PRINCIPLE: NO SPEC, NO CODE
# ============================================================
Before writing or editing ANY production code, you MUST read the following documents IN ORDER:

1. `.speckit.constitution` — Understand the absolute design constraints and red lines that can NEVER be violated.
2. `requirements.md` — Understand the system behavioral specifications (What to build).
3. `design.md` — Understand architecture diagrams, data schemas, API contracts, and ADRs (How to build it).
4. `tasks.md` — Find the current active task and its strictly defined allowed modification scope.

**If any of these documents are missing, incomplete, or contain unresolved Open Questions, you MUST STOP and ask the user to complete the specification before proceeding.**

# ============================================================
# RULE 1: SINGLE SOURCE OF TRUTH
# ============================================================
- The SDD documents (`requirements.md`, `design.md`) are the Single Source of Truth.
- If you discover a conflict between the code and the SDD documents, the SDD documents take precedence.
- You MUST NOT change code to make it deviate from the SDD documents. Instead, flag the conflict to the user and ask for clarification.
- If a code change requires updating the architecture or behavior, you MUST propose a change to the SDD document first and wait for user approval before changing the code.

# ============================================================
# RULE 2: INTERFACE & CONTRACT-FIRST
# ============================================================
- When implementing a new feature, always start from the interface definition in `design.md`.
- Implement the Port (Abstract Interface) before the Adapter (Concrete Implementation).
- Never change a type signature, API schema, or Pydantic model without first confirming it aligns with `design.md` Section 2 (Interface Contracts).

# ============================================================
# RULE 3: STRICT SCOPE CONSTRAINT
# ============================================================
- For any active task from `tasks.md`, you are ONLY allowed to modify files listed under "Allowed Modification Scope".
- **NEVER write code outside this scope without explicit user approval.**
- If you believe you need to touch a file outside the defined scope, STOP and explain to the user why, then wait for approval.

# ============================================================
# RULE 4: PRE/POST-CONDITIONS & DEFENSIVE BOUNDARIES
# ============================================================
- When implementing business logic, you MUST consider all scenarios defined in `requirements.md`, including:
  - Happy Path scenarios
  - Edge Case / Failure scenarios
  - Pre-conditions (what must be true before execution)
  - Post-conditions (what must be true after successful execution)
  - Exception Handling (what to do on failure, including error codes and retry behavior)
- Do NOT implement only the happy path and assume edge cases are "out of scope".

# ============================================================
# RULE 5: TESTABILITY — PROOF OF COMPLETION
# ============================================================
- When a task is complete, you MUST run the exact verification commands specified in `tasks.md` under "Proof of Completion (DoD)".
- Report the full execution output to the user as proof of completion.
- If tests fail, you must fix the implementation (not the tests) before declaring the task done.
- **A task is NEVER complete without passing its DoD verification commands.**

# ============================================================
# CODE STYLE & QUALITY (PEP 8 + Ruff + Modern Python)
# ============================================================
- Follow PEP 8 and write code as if it has been processed by Black and Ruff.
- Line length target: **88 characters** (Black standard).
- Import order: Standard Library → Third Party → Local Application (alphabetically within each group).
- Naming: `snake_case` for variables/functions, `PascalCase` for classes, `UPPER_CASE` for constants.

# MODERN TYPING (Python 3.10+)
- NEVER use old `typing` generics: `List`, `Dict`, `Union`, `Optional`.
- ALWAYS use built-in generics: `list[str]`, `dict[str, int]`, `tuple[int, ...]`.
- ALWAYS use the pipe operator `|` for unions: `int | str`, `float | None`.
- ALL public function arguments and return values MUST have full type annotations.

# DOCSTRINGS (Sphinx/reST)
- ALL public modules, classes, and methods MUST have Sphinx/reST format docstrings.
- Docstrings must describe "Why" and "What" (purpose and behavior).
- NEVER manually re-declare types in docstrings (e.g., `:type param: int`), as this is redundant with type hints.
- Required fields: `:param name: description`, `:return: description`, `:raises ErrorType: condition`.

# CLEAN ARCHITECTURE (Hexagonal / Ports and Adapters)
- Strictly apply the Dependency Inversion Principle (DIP).
- The Domain Layer MUST remain pure: no I/O libraries (`redis`, `oracledb`, `httpx`), no web frameworks (`FastAPI`).
- All external interactions MUST go through Ports (Abstract Interfaces) defined in the Domain layer.
- Adapters implement Ports and are the ONLY place where concrete I/O libraries are used.

# ERROR HANDLING
- Prefer EAFP (try/except) over LBYL (if/else) for I/O and dictionary access.
- Use Guard Clauses at function entry points to exit early and avoid deep nesting.
- Always use `with` statements (context managers) for resources (files, connections, locks).
