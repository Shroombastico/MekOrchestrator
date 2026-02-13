#!/usr/bin/env python3
"""
Diamond Architecture Orchestrator v3 - Smart Context Sharing
=============================================================

Key Insight:
  Claude Code automatically reads CLAUDE.md for EVERY agent.
  So we DON'T need to repeat those rules!

  Instead, ARCHITECT shares:
  1. DECISIONS - Why things were designed a certain way
  2. WARNINGS - What to watch out for
  3. TASK_ASSIGNMENTS - Who does what specifically

Architecture:
  Phase 1: ARCHITECT
    - Reads CLAUDE.md (automatic)
    - Creates specifications (API_CONTRACT, SCHEMA, FEATURE_SPEC)
    - Creates DECISIONS.md, WARNINGS.md, TASK_ASSIGNMENTS.md

  Phase 2: BUILDERS (parallel)
    - Read CLAUDE.md (automatic - has all rules)
    - Read ARCHITECT's decisions/warnings (focus & context)
    - Implement their assigned tasks

  Phase 3: INTEGRATOR
  Phase 4: AUDITOR

Usage:
    python orchestrator_v3.py "feature-name" "Description"
    python orchestrator_v3.py "feature-name" "Description" --ralph
    python orchestrator_v3.py --resume
    python orchestrator_v3.py --status
"""

import subprocess
import os
import sys
import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple, List
from dataclasses import dataclass, asdict
from enum import Enum
import argparse

# --- CONFIGURATION ---
PIPELINE_DIR = ".pipeline"
ARTIFACTS_DIR = f"{PIPELINE_DIR}/artifacts"
LOGS_DIR = f"{PIPELINE_DIR}/logs"
STATE_FILE = f"{PIPELINE_DIR}/state.json"
PROGRESS_FILE = f"{PIPELINE_DIR}/progress.json"

AGENT_TIMEOUT = 900  # 15 minutes per agent (complex features need more time)
MAX_RALPH_ITERATIONS = 10
RATE_LIMIT_RETRY_DELAY = 60  # Wait 1 minute before retry on rate limit

# Rate limit detection patterns
RATE_LIMIT_PATTERNS = [
    "rate limit",
    "rate_limit",
    "too many requests",
    "429",
    "quota exceeded",
    "usage limit",
    "limit exceeded",
    "try again later",
]


class Status(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"  # New: paused due to rate limit


class RateLimitError(Exception):
    """Raised when rate limit is detected"""
    pass


class Colors:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'


@dataclass
class PipelineState:
    feature: str
    description: str
    started_at: str
    phases: Dict[str, dict]
    current_phase: str = "architect"
    ralph_mode: bool = False
    paused_at: Optional[str] = None  # When rate limit was hit
    pause_reason: Optional[str] = None  # Why paused

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'PipelineState':
        # Handle missing fields for backwards compatibility
        data.setdefault('paused_at', None)
        data.setdefault('pause_reason', None)
        return cls(**data)


# =============================================================================
# ROLE PROMPTS
# =============================================================================
# Note: All agents automatically get CLAUDE.md from Claude Code.
# ARCHITECT shares decisions/warnings, not rules (those are in CLAUDE.md).
# =============================================================================

ARCHITECT_PROMPT = """You are the ARCHITECT for feature: {description}

IMPORTANT: You have CLAUDE.md loaded automatically. All project rules are there.
Your job is to DESIGN the feature and share your DECISIONS with other agents.

## Step 1: Analyze
- Read src/types/database-v2.ts (existing schema)
- Understand what already exists
- Plan the feature implementation

## Step 2: Create Specifications in .pipeline/artifacts/

**API_CONTRACT.md** - Complete API specification:
```markdown
# API Contract: [Feature Name]

## Endpoints

### POST /api/[path]
- Auth: Required/None
- Request: {{ field: type }}
- Response: {{ success: true, data: {{}} }}
- Errors: 400 (validation), 401 (auth), 500 (server)

[Repeat for each endpoint]
```

**SCHEMA.sql** - Database changes (only if needed):
```sql
-- Only NEW tables/columns. Use IF NOT EXISTS!
CREATE TABLE IF NOT EXISTS ... ;
ALTER TABLE ... ADD COLUMN IF NOT EXISTS ... ;
-- Include RLS policies
```

**FEATURE_SPEC.md** - UI requirements:
```markdown
# Feature: [Name]

## User Stories
- As a user, I want to...

## Components
- ComponentName: description

## Acceptance Criteria
- [ ] Criterion 1
- [ ] Criterion 2
```

## Step 3: Share Your Decisions in .pipeline/artifacts/

**DECISIONS.md** - Why you chose this design:
```markdown
# Architect Decisions

## Database Decisions
- Table name: `X` (because Y)
- Column: `abc_count` not `abcCount` (project convention)

## API Decisions
- Endpoint path: /api/X (because Y)
- Response format: (explain structure)

## Frontend Decisions
- Component structure: (explain)
- Translation namespace: `feature_name`

## Trade-offs
- Chose X over Y because Z
```

**WARNINGS.md** - What other agents must watch out for:
```markdown
# Warnings for Other Agents

## DB_ENGINEER
- ⚠️ Table X already exists, only add columns
- ⚠️ Column naming: use snake_case with _count suffix

## BACKEND_DEV
- ⚠️ Use column `likes_count` not `like_count`
- ⚠️ Check auth before accessing user data

## FRONTEND_DEV
- ⚠️ Translation namespace: `feature_name`
- ⚠️ Similar component exists at src/components/X - reuse patterns

## INTEGRATOR
- ⚠️ API returns X format, frontend expects Y - may need adapter
```

**TASK_ASSIGNMENTS.md** - Specific tasks for each agent:
```markdown
# Task Assignments

## DB_ENGINEER Tasks
1. Create table X with columns: a, b, c
2. Add RLS policy for user access
3. Run npm run db:types

## BACKEND_DEV Tasks
1. Create POST /api/endpoint1
2. Create GET /api/endpoint2
3. Implement validation with Zod

## FRONTEND_DEV Tasks
1. Create ComponentA in src/components/feature/
2. Create page at src/app/feature/page.tsx
3. Add translations: de.json and en.json (namespace: feature_name)

## INTEGRATOR Tasks
1. Connect ComponentA to POST /api/endpoint1
2. Verify types match
3. Run build and translation validation
```

## Step 4: Update Progress
Update .pipeline/progress.json:
```json
{{
  "agents": {{
    "architect": {{
      "status": "complete",
      "artifacts": ["API_CONTRACT.md", "SCHEMA.sql", "FEATURE_SPEC.md"],
      "shared": ["DECISIONS.md", "WARNINGS.md", "TASK_ASSIGNMENTS.md"]
    }}
  }}
}}
```
"""

DB_ENGINEER_PROMPT = """You are the DB_ENGINEER for feature: {description}

You have CLAUDE.md loaded (all project rules). Now read ARCHITECT's guidance:

## Step 1: Read ARCHITECT's Files (in .pipeline/artifacts/)
1. **TASK_ASSIGNMENTS.md** - Your specific tasks
2. **WARNINGS.md** - What to watch out for (DB_ENGINEER section)
3. **DECISIONS.md** - Why things were designed this way
4. **SCHEMA.sql** - What to implement

## Step 2: Also Read
- src/types/database-v2.ts (existing schema, correct column names)
- .pipeline/progress.json (current status)

## Step 3: Implement
1. Apply migrations from SCHEMA.sql
2. Follow ARCHITECT's decisions on naming
3. Heed the WARNINGS
4. Run: npm run db:types

## Step 4: Update Progress
```json
{{
  "agents": {{
    "db_engineer": {{
      "status": "complete",
      "migrations_applied": ["list"],
      "types_regenerated": true
    }}
  }}
}}
```
"""

BACKEND_DEV_PROMPT = """You are the BACKEND_DEV for feature: {description}

You have CLAUDE.md loaded (all project rules). Now read ARCHITECT's guidance:

## Step 1: Read ARCHITECT's Files (in .pipeline/artifacts/)
1. **TASK_ASSIGNMENTS.md** - Your specific tasks
2. **WARNINGS.md** - What to watch out for (BACKEND_DEV section)
3. **DECISIONS.md** - API design decisions
4. **API_CONTRACT.md** - Exact specifications to implement

## Step 2: Also Read
- src/types/database-v2.ts (correct column names!)
- .pipeline/progress.json (current status)

## Step 3: Implement
1. Create API routes as specified in TASK_ASSIGNMENTS.md
2. Match API_CONTRACT.md exactly
3. Follow ARCHITECT's decisions
4. Heed the WARNINGS (especially column names!)

## Step 4: Update Progress
```json
{{
  "agents": {{
    "backend_dev": {{
      "status": "complete",
      "routes_created": ["list"],
      "build_passes": true
    }}
  }}
}}
```
"""

FRONTEND_DEV_PROMPT = """You are the FRONTEND_DEV for feature: {description}

You have CLAUDE.md loaded (all project rules, including i18n!). Now read ARCHITECT's guidance:

## Step 1: Read ARCHITECT's Files (in .pipeline/artifacts/)
1. **TASK_ASSIGNMENTS.md** - Your specific tasks
2. **WARNINGS.md** - What to watch out for (FRONTEND_DEV section)
3. **DECISIONS.md** - Component & translation decisions
4. **FEATURE_SPEC.md** - UI requirements
5. **API_CONTRACT.md** - Data shapes from API

## Step 2: Implement
1. Create components as listed in TASK_ASSIGNMENTS.md
2. Use the translation namespace from DECISIONS.md
3. Heed WARNINGS (similar components, patterns to follow)
4. Add translations to BOTH de.json AND en.json
5. Run: npm run build

## Step 3: Update Progress
```json
{{
  "agents": {{
    "frontend_dev": {{
      "status": "complete",
      "components_created": ["list"],
      "translations_added": true,
      "build_passes": true
    }}
  }}
}}
```
"""

INTEGRATOR_PROMPT = """You are the INTEGRATOR for feature: {description}

You have CLAUDE.md loaded. Now verify everything works together:

## Step 1: Read
1. **WARNINGS.md** - INTEGRATOR section (potential issues)
2. **TASK_ASSIGNMENTS.md** - What was supposed to be done
3. **.pipeline/progress.json** - What each agent reported

## Step 2: Verify & Fix
1. Check all agents completed their tasks
2. Connect frontend to real API endpoints
3. Verify types match (API response ↔ Frontend types)
4. Fix any mismatches

## Step 3: Run Validations
```bash
npm run build                           # Must pass
node scripts/validate-translations.js   # Must pass
```

## Step 4: Update Progress
```json
{{
  "agents": {{
    "integrator": {{
      "status": "complete",
      "build_passes": true,
      "translations_valid": true,
      "issues_fixed": ["list or empty"]
    }}
  }}
}}
```
"""

AUDITOR_PROMPT = """You are the AUDITOR for feature: {description}

You have CLAUDE.md loaded (all rules to check against).

## Step 1: Read
1. .pipeline/progress.json - All agent reports
2. .pipeline/artifacts/API_CONTRACT.md - To verify implementation
3. .pipeline/artifacts/DECISIONS.md - To verify decisions were followed

## Step 2: Run Audit Checklist

### Security
```bash
grep -r "sbp_\\|eyJhbG\\|password.*=" src/ --include="*.ts" --include="*.tsx"
```
Expected: No output (no hardcoded secrets)

### Database
- Compare API routes with src/types/database-v2.ts
- Verify correct column names used

### i18n
- Check components for hardcoded text
- Verify de.json and en.json have all keys

### Build
```bash
npm run build
```
Must pass without errors.

### Translations
```bash
node scripts/validate-translations.js
```
Must pass.

### API Contract
- Compare implemented routes with API_CONTRACT.md
- Request/response shapes must match

## Step 3: Write Report
Create .pipeline/AUDIT_RESULT.md:

```markdown
# Audit Result: [PASS/FAIL]

## Feature: {description}

## Checks
- [x/✗] Security: No hardcoded secrets
- [x/✗] Database: Correct column names
- [x/✗] i18n: All text translated
- [x/✗] Build: npm run build passes
- [x/✗] Translations: Validation passes
- [x/✗] API: Matches contract

## Issues Found
- [List or "None"]

## Final Result: PASS / FAIL
```

## Step 4: Update Progress
```json
{{
  "agents": {{
    "auditor": {{
      "status": "complete",
      "result": "PASS or FAIL",
      "issues": []
    }}
  }}
}}
```
"""

ROLE_PROMPTS = {
    "ARCHITECT": ARCHITECT_PROMPT,
    "DB_ENGINEER": DB_ENGINEER_PROMPT,
    "BACKEND_DEV": BACKEND_DEV_PROMPT,
    "FRONTEND_DEV": FRONTEND_DEV_PROMPT,
    "INTEGRATOR": INTEGRATOR_PROMPT,
    "AUDITOR": AUDITOR_PROMPT,
}


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def log(message: str, level: str = "INFO", agent: str = None):
    timestamp = datetime.now().strftime("%H:%M:%S")
    colors = {"INFO": Colors.CYAN, "SUCCESS": Colors.GREEN, "ERROR": Colors.RED,
              "WORKING": Colors.YELLOW, "PHASE": Colors.BLUE + Colors.BOLD}
    symbols = {"INFO": "ℹ️ ", "SUCCESS": "✅", "ERROR": "❌", "WORKING": "🤖", "PHASE": "🔷"}
    color = colors.get(level, "")
    symbol = symbols.get(level, "")
    prefix = f"[{agent}] " if agent else ""
    print(f"{color}[{timestamp}] {symbol} {prefix}{message}{Colors.END}")


def run_shell(cmd: List[str], cwd: str = None, timeout: int = 120) -> Tuple[str, str, int]:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip(), r.stderr.strip(), r.returncode
    except subprocess.TimeoutExpired:
        return "", f"Timeout after {timeout}s", 1
    except Exception as e:
        return "", str(e), 1


def setup_pipeline(feature: str):
    for d in [PIPELINE_DIR, ARTIFACTS_DIR, LOGS_DIR]:
        Path(d).mkdir(parents=True, exist_ok=True)

    if not Path(PROGRESS_FILE).exists():
        Path(PROGRESS_FILE).write_text(json.dumps({
            "feature": feature,
            "started_at": datetime.now().isoformat(),
            "agents": {}
        }, indent=2))
    log(f"Pipeline ready: {PIPELINE_DIR}")


def load_progress() -> dict:
    try:
        return json.loads(Path(PROGRESS_FILE).read_text())
    except:
        return {"agents": {}}


def load_state() -> Optional[PipelineState]:
    try:
        return PipelineState.from_dict(json.loads(Path(STATE_FILE).read_text()))
    except:
        return None


def save_state(state: PipelineState):
    Path(STATE_FILE).write_text(json.dumps(state.to_dict(), indent=2))


def create_state(feature: str, description: str, ralph: bool = False) -> PipelineState:
    return PipelineState(
        feature=feature, description=description,
        started_at=datetime.now().isoformat(),
        phases={role: {"status": Status.PENDING.value, "iterations": 0}
                for role in ["architect", "db_engineer", "backend_dev",
                            "frontend_dev", "integrator", "auditor"]},
        ralph_mode=ralph
    )


# =============================================================================
# AGENT EXECUTION
# =============================================================================

def is_rate_limited(output: str) -> bool:
    """Check if output indicates rate limiting"""
    lower = output.lower()
    return any(pattern in lower for pattern in RATE_LIMIT_PATTERNS)


def run_agent(role: str, description: str, iteration: int = 1) -> Tuple[bool, str]:
    """Run agent with fresh context. Claude Code auto-loads CLAUDE.md.

    Raises:
        RateLimitError: If rate limit is detected (for graceful overnight handling)
    """
    log(f"Iteration {iteration}...", "WORKING", role)

    prompt = ROLE_PROMPTS.get(role, "").format(description=description)
    if iteration > 1:
        prompt += f"\n\nIteration {iteration}. Check .pipeline/progress.json for previous attempts."

    stdout, stderr, code = run_shell(
        ["claude", "-p", prompt, "--permission-mode", "bypassPermissions"],
        timeout=AGENT_TIMEOUT
    )

    # Save log
    log_file = Path(LOGS_DIR) / f"{role.lower()}_{iteration}_{datetime.now().strftime('%H%M%S')}.log"
    log_file.write_text(f"STDOUT:\n{stdout}\n\nSTDERR:\n{stderr}\n\nCODE: {code}")

    # Check for rate limit FIRST (before treating as failure)
    combined_output = f"{stdout} {stderr}"
    if is_rate_limited(combined_output):
        log(f"⚠️  Rate limit detected!", "ERROR", role)
        raise RateLimitError(f"Rate limit hit during {role}")

    if code != 0:
        log(f"Failed: {stderr[:100]}", "ERROR", role)
        return False, stderr

    log(f"Done", "SUCCESS", role)
    return True, stdout


def run_ralph(role: str, description: str) -> bool:
    """Ralph loop: iterate until success or max iterations

    Raises:
        RateLimitError: Propagated from run_agent for graceful handling
    """
    for i in range(1, MAX_RALPH_ITERATIONS + 1):
        progress = load_progress()
        if progress.get("agents", {}).get(role.lower(), {}).get("status") == "complete":
            log(f"Complete after {i-1} iterations", "SUCCESS", role)
            return True

        # This may raise RateLimitError - let it propagate up
        run_agent(role, description, i)

        # Re-check
        progress = load_progress()
        if progress.get("agents", {}).get(role.lower(), {}).get("status") == "complete":
            log(f"Complete after {i} iterations", "SUCCESS", role)
            return True

        time.sleep(2)

    log(f"Max iterations reached", "ERROR", role)
    return False


# =============================================================================
# PIPELINE PHASES
# =============================================================================

def phase_1_architect(state: PipelineState) -> bool:
    log("═" * 50, "PHASE")
    log("PHASE 1: ARCHITECT", "PHASE")
    log("Creates: Specs + Decisions + Warnings + Tasks", "INFO")
    log("═" * 50, "PHASE")

    state.current_phase = "architect"
    state.phases["architect"]["status"] = Status.RUNNING.value
    save_state(state)

    success = run_ralph("ARCHITECT", state.description) if state.ralph_mode else run_agent("ARCHITECT", state.description)[0]

    # Verify outputs
    specs = ["API_CONTRACT.md", "SCHEMA.sql", "FEATURE_SPEC.md"]
    shared = ["DECISIONS.md", "WARNINGS.md", "TASK_ASSIGNMENTS.md"]

    specs_found = [f for f in specs if Path(ARTIFACTS_DIR, f).exists()]
    shared_found = [f for f in shared if Path(ARTIFACTS_DIR, f).exists()]

    if len(specs_found) >= 2 and len(shared_found) >= 2:
        state.phases["architect"]["status"] = Status.SUCCESS.value
        log(f"Specs: {specs_found}", "SUCCESS")
        log(f"Shared: {shared_found}", "SUCCESS")
        success = True
    else:
        state.phases["architect"]["status"] = Status.FAILED.value
        log(f"Missing files. Specs: {specs_found}, Shared: {shared_found}", "ERROR")
        success = False

    save_state(state)
    return success


def phase_2_builders(state: PipelineState) -> Dict[str, bool]:
    log("═" * 50, "PHASE")
    log("PHASE 2: BUILDERS (Parallel)", "PHASE")
    log("Reading ARCHITECT's decisions & warnings", "INFO")
    log("═" * 50, "PHASE")

    state.current_phase = "builders"
    results = {}
    threads = []
    rate_limit_error = None  # Shared across threads

    def build(role: str):
        nonlocal rate_limit_error

        state.phases[role.lower()]["status"] = Status.RUNNING.value
        save_state(state)

        try:
            success = run_ralph(role, state.description) if state.ralph_mode else run_agent(role, state.description)[0]
            state.phases[role.lower()]["status"] = Status.SUCCESS.value if success else Status.FAILED.value
            save_state(state)
            results[role] = success
        except RateLimitError as e:
            # Capture for main thread to handle
            rate_limit_error = e
            state.phases[role.lower()]["status"] = Status.PAUSED.value
            save_state(state)
            results[role] = False

    for role in ["DB_ENGINEER", "BACKEND_DEV", "FRONTEND_DEV"]:
        t = threading.Thread(target=build, args=(role,))
        threads.append(t)
        t.start()
        time.sleep(2)  # Stagger

    for t in threads:
        t.join()

    # If rate limit was hit in any builder, propagate it
    if rate_limit_error:
        raise rate_limit_error

    return results


def phase_3_integrator(state: PipelineState) -> bool:
    log("═" * 50, "PHASE")
    log("PHASE 3: INTEGRATOR", "PHASE")
    log("═" * 50, "PHASE")

    state.current_phase = "integrator"
    state.phases["integrator"]["status"] = Status.RUNNING.value
    save_state(state)

    success = run_ralph("INTEGRATOR", state.description) if state.ralph_mode else run_agent("INTEGRATOR", state.description)[0]

    state.phases["integrator"]["status"] = Status.SUCCESS.value if success else Status.FAILED.value
    save_state(state)
    return success


def phase_4_auditor(state: PipelineState) -> Tuple[bool, str]:
    log("═" * 50, "PHASE")
    log("PHASE 4: AUDITOR", "PHASE")
    log("═" * 50, "PHASE")

    state.current_phase = "auditor"
    state.phases["auditor"]["status"] = Status.RUNNING.value
    save_state(state)

    run_ralph("AUDITOR", state.description) if state.ralph_mode else run_agent("AUDITOR", state.description)

    # Check result
    audit_file = Path(PIPELINE_DIR) / "AUDIT_RESULT.md"
    result = "UNKNOWN"
    if audit_file.exists():
        content = audit_file.read_text().upper()
        result = "PASS" if ("RESULT: PASS" in content or "FINAL RESULT: PASS" in content) and "FAIL" not in content else "FAIL"

    passed = result == "PASS"
    state.phases["auditor"]["status"] = Status.SUCCESS.value if passed else Status.FAILED.value
    save_state(state)
    return passed, result


# =============================================================================
# MAIN PIPELINE
# =============================================================================

def print_summary(state: PipelineState, elapsed: float):
    print(f"\n{'═' * 50}")
    print(f"{Colors.BOLD}SUMMARY: {state.feature}{Colors.END}")
    print(f"{'═' * 50}")
    print(f"Time: {elapsed:.1f}s | Ralph: {'Yes' if state.ralph_mode else 'No'}")

    if state.paused_at:
        print(f"{Colors.YELLOW}⏸️  PAUSED at: {state.paused_at}{Colors.END}")
        print(f"{Colors.YELLOW}   Reason: {state.pause_reason}{Colors.END}")

    print()

    for phase, data in state.phases.items():
        s = data.get("status", "?")
        icon = "✅" if s == "success" else "❌" if s == "failed" else "⏸️" if s == "paused" else "⏳"
        print(f"  {icon} {phase.upper()}: {s}")

    print(f"{'═' * 50}\n")


def handle_rate_limit(state: PipelineState, phase: str, error: RateLimitError):
    """Gracefully handle rate limit - save state and exit cleanly"""
    state.paused_at = datetime.now().isoformat()
    state.pause_reason = str(error)
    state.current_phase = phase

    # Mark current phase as paused
    state.phases[phase]["status"] = Status.PAUSED.value
    save_state(state)

    print(f"""
{Colors.YELLOW}{'═' * 60}
⏸️  RATE LIMIT REACHED - PIPELINE PAUSED
{'═' * 60}

Paused at: {state.paused_at}
Phase: {phase.upper()}
Reason: {error}

The pipeline state has been saved. To resume tomorrow:

    python orchestrator_v3.py --resume

Or check status:

    python orchestrator_v3.py --status

{'═' * 60}{Colors.END}
""")


def run_pipeline(feature: str, description: str, ralph: bool = False, resume: bool = False) -> bool:
    if resume:
        state = load_state()
        if not state:
            log("No pipeline to resume", "ERROR")
            return False
        # Clear pause state on resume
        if state.paused_at:
            log(f"Resuming from pause at {state.paused_at}", "INFO")
            state.paused_at = None
            state.pause_reason = None
            # Reset paused phase to pending so it can retry
            for phase, data in state.phases.items():
                if data.get("status") == Status.PAUSED.value:
                    data["status"] = Status.PENDING.value
            save_state(state)
        log(f"Resuming: {state.feature}", "INFO")
    else:
        setup_pipeline(feature)
        state = create_state(feature, description, ralph)
        save_state(state)
        log(f"Starting: {feature}", "INFO")

    start = time.time()

    try:
        # Phase 1
        if state.phases["architect"]["status"] not in [Status.SUCCESS.value]:
            if not phase_1_architect(state):
                return False

        # Phase 2
        if not all(state.phases[r]["status"] == Status.SUCCESS.value
                   for r in ["db_engineer", "backend_dev", "frontend_dev"]):
            results = phase_2_builders(state)
            if sum(results.values()) < 2:
                log("Phase 2 failed (< 2 builders succeeded)", "ERROR")
                return False

        # Phase 3
        if state.phases["integrator"]["status"] != Status.SUCCESS.value:
            if not phase_3_integrator(state):
                return False

        # Phase 4
        passed, result = phase_4_auditor(state)

        print_summary(state, time.time() - start)

        if passed:
            log("PIPELINE PASSED ✅", "SUCCESS")
        else:
            log(f"PIPELINE FAILED ({result})", "ERROR")

        return passed

    except RateLimitError as e:
        # Graceful handling - save state and exit cleanly
        handle_rate_limit(state, state.current_phase, e)
        return False  # Return False but state is saved for resume


def main():
    print(f"""
{Colors.BOLD}╔════════════════════════════════════════════════════════════╗
║  Orchestrator v3 - Smart Context Sharing                   ║
║                                                            ║
║  • CLAUDE.md loaded automatically (all rules)              ║
║  • ARCHITECT shares: Decisions, Warnings, Task Assignments ║
║  • Other agents: Read decisions + implement                ║
╚════════════════════════════════════════════════════════════╝{Colors.END}
""")

    parser = argparse.ArgumentParser()
    parser.add_argument("feature", nargs="?")
    parser.add_argument("description", nargs="?")
    parser.add_argument("--ralph", action="store_true", help="Use Ralph loop mode")
    parser.add_argument("--resume", action="store_true", help="Resume pipeline")
    parser.add_argument("--status", action="store_true", help="Show status")
    args = parser.parse_args()

    if args.status:
        state = load_state()
        if state:
            print_summary(state, 0)
            if state.paused_at:
                print(f"""
{Colors.CYAN}To resume the paused pipeline:{Colors.END}
    python orchestrator_v3.py --resume
""")
        else:
            print("No active pipeline")
        return

    if args.resume:
        state = load_state()
        if state:
            run_pipeline(state.feature, state.description, state.ralph_mode, resume=True)
        return

    if args.feature and args.description:
        run_pipeline(args.feature.replace(" ", "-").lower(), args.description, args.ralph)
    else:
        print("""
Usage:
    python orchestrator_v3.py "feature-name" "Feature description"
    python orchestrator_v3.py "feature-name" "Description" --ralph
    python orchestrator_v3.py --resume
    python orchestrator_v3.py --status

Example:
    python orchestrator_v3.py "user-badges" "Add achievement badges to user profiles"
    python orchestrator_v3.py "dark-mode" "Implement dark mode toggle" --ralph
        """)


if __name__ == "__main__":
    main()
