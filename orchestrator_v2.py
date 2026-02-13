#!/usr/bin/env python3
"""
Diamond Architecture Orchestrator v2 - Ralph-Optimized
=======================================================

Key improvements over v1:
1. FRESH CONTEXT per agent (no context pollution)
2. STATE IN FILES (not in LLM memory)
3. MINIMAL PROMPTS (no full CLAUDE.md in context)
4. RALPH LOOP integration for iterative phases
5. ~70% LESS TOKENS than v1

Architecture:
  Phase 1: ARCHITECT (defines contracts)
  Phase 2: BUILDERS (parallel, fresh context each)
  Phase 3: INTEGRATOR (merges all work)
  Phase 4: AUDITOR (quality gate)

State Management:
  .pipeline/
  ├── state.json           # Pipeline state
  ├── progress.json        # What's done
  ├── artifacts/           # Shared artifacts
  │   ├── API_CONTRACT.md
  │   ├── SCHEMA.sql
  │   └── FEATURE_SPEC.md
  └── logs/                # Agent logs

Usage:
    python orchestrator_v2.py "feature-name" "Description"
    python orchestrator_v2.py --resume "feature-name"
    python orchestrator_v2.py --status "feature-name"
    python orchestrator_v2.py --ralph "feature-name"  # Use Ralph loop mode

Requirements:
    - Claude CLI installed (claude --version)
    - Git repository
    - Python 3.8+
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
from dataclasses import dataclass, asdict, field
from enum import Enum
import shutil
import argparse

# --- CONFIGURATION ---
PIPELINE_DIR = ".pipeline"
ARTIFACTS_DIR = f"{PIPELINE_DIR}/artifacts"
LOGS_DIR = f"{PIPELINE_DIR}/logs"
STATE_FILE = f"{PIPELINE_DIR}/state.json"
PROGRESS_FILE = f"{PIPELINE_DIR}/progress.json"
CONTEXT_FILE = "orchestrator-v2/CONTEXT_MINIMAL.md"  # Condensed project rules (~1,500 tokens)

# Ralph-optimized timeouts (shorter = fresher context)
AGENT_TIMEOUT = 300  # 5 minutes per iteration (was 15 in v1)
MAX_RALPH_ITERATIONS = 10  # Max iterations per agent
CONTEXT_REFRESH_THRESHOLD = 0.7  # Refresh at 70% context (never hit 80%)


class Status(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    ITERATING = "iterating"  # New: Ralph loop in progress


class Colors:
    """ANSI colors for terminal output"""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


@dataclass
class AgentProgress:
    """Track what each agent has accomplished (stored in files, not context)"""
    tasks_completed: List[str] = field(default_factory=list)
    tasks_remaining: List[str] = field(default_factory=list)
    files_created: List[str] = field(default_factory=list)
    files_modified: List[str] = field(default_factory=list)
    errors_encountered: List[str] = field(default_factory=list)
    iterations: int = 0
    last_action: str = ""


@dataclass
class PipelineState:
    """Pipeline state - stored in .pipeline/state.json"""
    feature: str
    description: str
    started_at: str
    phases: Dict[str, dict]
    current_phase: str = "architect"
    total_tokens_used: int = 0
    total_cost_usd: float = 0.0
    ralph_mode: bool = False

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'PipelineState':
        return cls(**data)


# === MINIMAL ROLE PROMPTS ===
# These are intentionally SHORT - no full CLAUDE.md!
# State comes from files, not from prompt.

ROLE_PROMPTS = {
    "ARCHITECT": """You are the ARCHITECT. Design specifications for: {description}

READ these files first:
- .pipeline/progress.json (what's already done)
- src/types/database-v2.ts (existing schema - DO NOT duplicate!)

CREATE these artifacts in .pipeline/artifacts/:
1. API_CONTRACT.md - API endpoints with exact request/response JSON
2. SCHEMA.sql - ONLY new tables/columns (use IF NOT EXISTS)
3. FEATURE_SPEC.md - UI requirements and acceptance criteria

RULES:
- Check existing schema before designing new tables
- Use existing patterns from the codebase
- NO application code - specifications only

When done, update .pipeline/progress.json with:
{{"architect": {{"status": "complete", "artifacts": ["API_CONTRACT.md", "SCHEMA.sql", "FEATURE_SPEC.md"]}}}}
""",

    "DB_ENGINEER": """You are the DB_ENGINEER. Implement database changes.

READ these files:
- .pipeline/artifacts/SCHEMA.sql (what to implement)
- .pipeline/progress.json (current status)
- src/types/database-v2.ts (existing types)

TASKS:
1. Apply migrations from SCHEMA.sql
2. Verify tables/columns exist after creation
3. Run: npm run db:types (regenerate TypeScript types)

RULES:
- NEVER drop existing tables/columns
- Use IF NOT EXISTS guards
- Test RLS policies work

When done, update .pipeline/progress.json with:
{{"db_engineer": {{"status": "complete", "migrations_applied": [...], "types_regenerated": true}}}}
""",

    "BACKEND_DEV": """You are the BACKEND_DEV. Implement API routes.

READ these files:
- .pipeline/artifacts/API_CONTRACT.md (exact specifications)
- .pipeline/progress.json (current status)
- src/types/database-v2.ts (correct column names!)

TASKS:
1. Create API routes in src/app/api/
2. Use Zod for validation (match contract exactly)
3. Follow existing Supabase patterns
4. Handle errors as specified in contract

RULES:
- Match API_CONTRACT.md exactly
- Use CORRECT column names from database-v2.ts
- No hardcoded secrets

When done, update .pipeline/progress.json with:
{{"backend_dev": {{"status": "complete", "routes_created": [...], "build_passes": true}}}}
""",

    "FRONTEND_DEV": """You are the FRONTEND_DEV. Build UI components.

READ these files:
- .pipeline/artifacts/API_CONTRACT.md (data shapes)
- .pipeline/artifacts/FEATURE_SPEC.md (UI requirements)
- .pipeline/progress.json (current status)

TASKS:
1. Create components in src/components/
2. Create pages in src/app/ as needed
3. Add translations to messages/de.json AND messages/en.json
4. Use existing shadcn/ui components
5. Run: npm run build (must pass)

RULES:
- ALL user-facing text must use useTranslations()
- Import from @/lib/i18n-hooks, NOT from next-intl
- Mobile-first responsive design

When done, update .pipeline/progress.json with:
{{"frontend_dev": {{"status": "complete", "components_created": [...], "translations_added": true, "build_passes": true}}}}
""",

    "INTEGRATOR": """You are the INTEGRATOR. Wire everything together.

READ these files:
- .pipeline/progress.json (what each agent completed)
- .pipeline/artifacts/* (all specifications)

TASKS:
1. Verify all parts work together
2. Connect frontend to real API endpoints
3. Ensure types are consistent
4. Run: npm run build (must pass)
5. Run: node scripts/validate-translations.js

FIX any integration issues:
- Type mismatches
- Import errors
- Missing translations

When done, update .pipeline/progress.json with:
{{"integrator": {{"status": "complete", "build_passes": true, "translations_valid": true}}}}
""",

    "AUDITOR": """You are the AUDITOR. Final quality gate.

READ these files:
- .pipeline/progress.json (all agent results)
- .pipeline/artifacts/API_CONTRACT.md (verify implementation matches)

CHECKLIST (all must pass):
[ ] Security: No hardcoded secrets (grep for API keys, passwords)
[ ] Database: Correct column names (match database-v2.ts)
[ ] i18n: All text in de.json AND en.json
[ ] TypeScript: npm run build passes
[ ] Translations: node scripts/validate-translations.js passes
[ ] API: Implementation matches contract
[ ] Scope: No out-of-scope changes

Write .pipeline/AUDIT_RESULT.md with:
- PASS or FAIL
- Details for each check
- Files changed
- Issues found

Update .pipeline/progress.json with:
{{"auditor": {{"status": "complete", "result": "PASS/FAIL", "issues": [...]}}}}
"""
}


def log(message: str, level: str = "INFO", agent: str = None):
    """Colored logging"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    colors = {
        "INFO": Colors.CYAN,
        "SUCCESS": Colors.GREEN,
        "ERROR": Colors.RED,
        "WORKING": Colors.YELLOW,
        "PHASE": Colors.BLUE + Colors.BOLD,
        "RALPH": Colors.YELLOW + Colors.BOLD,
    }
    symbols = {
        "INFO": "ℹ️ ",
        "SUCCESS": "✅",
        "ERROR": "❌",
        "WORKING": "🤖",
        "PHASE": "🔷",
        "RALPH": "🔄",
    }
    color = colors.get(level, "")
    symbol = symbols.get(level, "")
    prefix = f"[{agent}] " if agent else ""
    print(f"{color}[{timestamp}] {symbol} {prefix}{message}{Colors.END}")


def run_shell(command: List[str], cwd: str = None, timeout: int = 120) -> Tuple[str, str, int]:
    """Run shell command with timeout"""
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return result.stdout.strip(), result.stderr.strip(), result.returncode
    except subprocess.TimeoutExpired:
        return "", f"Timeout after {timeout}s", 1
    except Exception as e:
        return "", str(e), 1


def setup_pipeline_directory(feature: str):
    """Create .pipeline directory structure"""
    dirs = [PIPELINE_DIR, ARTIFACTS_DIR, LOGS_DIR]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)

    # Initialize progress.json
    progress_file = Path(PROGRESS_FILE)
    if not progress_file.exists():
        progress_file.write_text(json.dumps({
            "feature": feature,
            "started_at": datetime.now().isoformat(),
            "agents": {}
        }, indent=2))

    log(f"Pipeline directory ready: {PIPELINE_DIR}", "INFO")


def load_progress() -> dict:
    """Load progress from file"""
    try:
        return json.loads(Path(PROGRESS_FILE).read_text())
    except:
        return {"agents": {}}


def save_progress(progress: dict):
    """Save progress to file"""
    Path(PROGRESS_FILE).write_text(json.dumps(progress, indent=2))


def load_state() -> Optional[PipelineState]:
    """Load pipeline state"""
    try:
        data = json.loads(Path(STATE_FILE).read_text())
        return PipelineState.from_dict(data)
    except:
        return None


def save_state(state: PipelineState):
    """Save pipeline state"""
    Path(STATE_FILE).write_text(json.dumps(state.to_dict(), indent=2))


def create_initial_state(feature: str, description: str, ralph_mode: bool = False) -> PipelineState:
    """Create fresh pipeline state"""
    return PipelineState(
        feature=feature,
        description=description,
        started_at=datetime.now().isoformat(),
        phases={
            "architect": {"status": Status.PENDING.value, "iterations": 0},
            "db_engineer": {"status": Status.PENDING.value, "iterations": 0},
            "backend_dev": {"status": Status.PENDING.value, "iterations": 0},
            "frontend_dev": {"status": Status.PENDING.value, "iterations": 0},
            "integrator": {"status": Status.PENDING.value, "iterations": 0},
            "auditor": {"status": Status.PENDING.value, "iterations": 0},
        },
        ralph_mode=ralph_mode
    )


def load_minimal_context() -> str:
    """Load the condensed project context (~1,500 tokens instead of ~14,000)"""
    context_path = Path(CONTEXT_FILE)
    if context_path.exists():
        return context_path.read_text()

    # Fallback: try relative to script location
    script_dir = Path(__file__).parent
    alt_path = script_dir / "CONTEXT_MINIMAL.md"
    if alt_path.exists():
        return alt_path.read_text()

    log(f"Warning: {CONTEXT_FILE} not found, agents won't have project context", "WARN")
    return ""


def run_agent_fresh(role: str, description: str, iteration: int = 1) -> Tuple[bool, str]:
    """
    Run agent with FRESH CONTEXT (Ralph principle #1)

    Key differences from v1:
    - No --continue flag (fresh context)
    - MINIMAL context (~1,500 tokens from CONTEXT_MINIMAL.md)
    - State read from files, not prompt
    - Short timeout (prevents context bloat)

    Information Flow:
    1. Agent receives: Minimal project rules + Role-specific prompt
    2. Agent reads: .pipeline/progress.json (what other agents did)
    3. Agent reads: .pipeline/artifacts/* (specifications)
    4. Agent writes: Code + updates progress.json
    """
    log(f"Starting {role} (iteration {iteration})...", "WORKING", role)

    # Load minimal project context (~1,500 tokens)
    minimal_context = load_minimal_context()

    # Build role-specific prompt from template
    prompt_template = ROLE_PROMPTS.get(role, "")
    role_prompt = prompt_template.format(description=description)

    # Combine: Minimal Context + Role Prompt
    # This gives agents project knowledge WITHOUT loading full CLAUDE.md
    prompt = f"""# Project Context (MUST FOLLOW)
{minimal_context}

# Your Role and Task
{role_prompt}"""

    # Add iteration context if retrying
    if iteration > 1:
        prompt += f"\n\nThis is iteration {iteration}. Check .pipeline/progress.json for what was attempted before."

    cmd = [
        "claude",
        "-p", prompt,
        "--dangerously-skip-permissions",
        # NO --continue = Fresh context every time!
    ]

    stdout, stderr, code = run_shell(cmd, timeout=AGENT_TIMEOUT)

    # Save log
    log_file = Path(LOGS_DIR) / f"{role.lower()}_{iteration}_{datetime.now().strftime('%H%M%S')}.log"
    log_file.write_text(f"STDOUT:\n{stdout}\n\nSTDERR:\n{stderr}\n\nEXIT CODE: {code}")

    if code != 0:
        log(f"Agent failed: {stderr[:200]}", "ERROR", role)
        return False, stderr

    log(f"Completed iteration {iteration}", "SUCCESS", role)
    return True, stdout


def run_agent_ralph_loop(role: str, description: str, max_iterations: int = MAX_RALPH_ITERATIONS) -> bool:
    """
    Run agent in Ralph loop mode (iterate until success)

    Ralph principles:
    - Fresh context each iteration
    - State in files (progress.json)
    - Exit when done signal detected
    - Max iterations for safety
    """
    log(f"Starting Ralph loop for {role} (max {max_iterations} iterations)", "RALPH", role)

    for iteration in range(1, max_iterations + 1):
        # Check if already done (from progress.json)
        progress = load_progress()
        agent_progress = progress.get("agents", {}).get(role.lower(), {})

        if agent_progress.get("status") == "complete":
            log(f"Already complete (detected from progress.json)", "SUCCESS", role)
            return True

        # Run with fresh context
        success, output = run_agent_fresh(role, description, iteration)

        # Check completion from progress.json (state in files, not context)
        progress = load_progress()
        agent_progress = progress.get("agents", {}).get(role.lower(), {})

        if agent_progress.get("status") == "complete":
            log(f"Completed after {iteration} iterations", "SUCCESS", role)
            return True

        if not success:
            log(f"Iteration {iteration} failed, retrying...", "RALPH", role)
            time.sleep(2)  # Brief pause before retry
            continue

    log(f"Max iterations ({max_iterations}) reached", "ERROR", role)
    return False


def run_phase_1_architect(state: PipelineState) -> bool:
    """Phase 1: Architect defines specifications"""
    log("═" * 60, "PHASE")
    log("PHASE 1: ARCHITECTURE (Defining the Truth)", "PHASE")
    log("═" * 60, "PHASE")

    state.phases["architect"]["status"] = Status.RUNNING.value
    save_state(state)

    if state.ralph_mode:
        success = run_agent_ralph_loop("ARCHITECT", state.description)
    else:
        success, _ = run_agent_fresh("ARCHITECT", state.description)

    # Verify artifacts were created
    artifacts_created = []
    for artifact in ["API_CONTRACT.md", "SCHEMA.sql", "FEATURE_SPEC.md"]:
        if Path(ARTIFACTS_DIR, artifact).exists():
            artifacts_created.append(artifact)

    if len(artifacts_created) >= 2:  # At least 2 artifacts
        state.phases["architect"]["status"] = Status.SUCCESS.value
        state.phases["architect"]["artifacts"] = artifacts_created
        log(f"Created artifacts: {artifacts_created}", "SUCCESS", "ARCHITECT")
    else:
        state.phases["architect"]["status"] = Status.FAILED.value
        log(f"Missing artifacts. Created: {artifacts_created}", "ERROR", "ARCHITECT")
        success = False

    save_state(state)
    return success


def run_phase_2_builders(state: PipelineState) -> Dict[str, bool]:
    """Phase 2: Run builders in parallel with fresh context"""
    log("═" * 60, "PHASE")
    log("PHASE 2: PARALLEL BUILD (Fresh Context per Agent)", "PHASE")
    log("═" * 60, "PHASE")

    builders = ["DB_ENGINEER", "BACKEND_DEV", "FRONTEND_DEV"]
    results = {}
    threads = []

    def run_builder(role: str):
        state.phases[role.lower()]["status"] = Status.RUNNING.value
        save_state(state)

        if state.ralph_mode:
            success = run_agent_ralph_loop(role, state.description)
        else:
            success, _ = run_agent_fresh(role, state.description)

        state.phases[role.lower()]["status"] = Status.SUCCESS.value if success else Status.FAILED.value
        save_state(state)
        results[role] = success

    # Start builders in parallel
    for role in builders:
        t = threading.Thread(target=run_builder, args=(role,))
        threads.append(t)
        t.start()
        time.sleep(2)  # Stagger to avoid conflicts

    # Wait for all
    for t in threads:
        t.join()

    return results


def run_phase_3_integrator(state: PipelineState) -> bool:
    """Phase 3: Integrate all work"""
    log("═" * 60, "PHASE")
    log("PHASE 3: INTEGRATION", "PHASE")
    log("═" * 60, "PHASE")

    state.phases["integrator"]["status"] = Status.RUNNING.value
    save_state(state)

    if state.ralph_mode:
        success = run_agent_ralph_loop("INTEGRATOR", state.description)
    else:
        success, _ = run_agent_fresh("INTEGRATOR", state.description)

    state.phases["integrator"]["status"] = Status.SUCCESS.value if success else Status.FAILED.value
    save_state(state)
    return success


def run_phase_4_auditor(state: PipelineState) -> Tuple[bool, str]:
    """Phase 4: Final audit"""
    log("═" * 60, "PHASE")
    log("PHASE 4: FINAL AUDIT", "PHASE")
    log("═" * 60, "PHASE")

    state.phases["auditor"]["status"] = Status.RUNNING.value
    save_state(state)

    if state.ralph_mode:
        success = run_agent_ralph_loop("AUDITOR", state.description)
    else:
        success, _ = run_agent_fresh("AUDITOR", state.description)

    # Check audit result
    audit_file = Path(PIPELINE_DIR) / "AUDIT_RESULT.md"
    result = "UNKNOWN"

    if audit_file.exists():
        content = audit_file.read_text().upper()
        if "PASS" in content and "FAIL" not in content:
            result = "PASS"
        elif "FAIL" in content:
            result = "FAIL"

    passed = result == "PASS"
    state.phases["auditor"]["status"] = Status.SUCCESS.value if passed else Status.FAILED.value
    state.phases["auditor"]["result"] = result
    save_state(state)

    return passed, result


def print_summary(state: PipelineState, elapsed: float):
    """Print pipeline summary"""
    print(f"\n{'═' * 60}")
    print(f"{Colors.BOLD}PIPELINE SUMMARY: {state.feature}{Colors.END}")
    print(f"{'═' * 60}")
    print(f"Description: {state.description}")
    print(f"Duration: {elapsed:.1f}s")
    print(f"Ralph Mode: {'Yes' if state.ralph_mode else 'No'}")
    print(f"\nPhase Results:")

    for phase, data in state.phases.items():
        status = data.get("status", "unknown")
        iterations = data.get("iterations", 0)
        icon = "✅" if status == "success" else "❌" if status == "failed" else "⏳"
        iter_str = f" ({iterations} iter)" if iterations > 0 else ""
        print(f"  {icon} {phase.upper()}: {status}{iter_str}")

    print(f"{'═' * 60}\n")


def run_pipeline(feature: str, description: str, ralph_mode: bool = False, resume: bool = False):
    """Run the complete pipeline"""

    # Setup or resume
    if resume:
        state = load_state()
        if not state:
            log(f"No pipeline found for: {feature}", "ERROR")
            return False
        log(f"Resuming pipeline: {feature}", "INFO")
    else:
        setup_pipeline_directory(feature)
        state = create_initial_state(feature, description, ralph_mode)
        save_state(state)
        log(f"Starting new pipeline: {feature}", "INFO")

    start_time = time.time()

    # Phase 1
    if state.phases["architect"]["status"] != Status.SUCCESS.value:
        if not run_phase_1_architect(state):
            log("Pipeline failed at Phase 1", "ERROR")
            return False

    # Phase 2
    phase2_done = all(
        state.phases[p]["status"] == Status.SUCCESS.value
        for p in ["db_engineer", "backend_dev", "frontend_dev"]
    )

    if not phase2_done:
        results = run_phase_2_builders(state)
        success_count = sum(1 for v in results.values() if v)
        if success_count < 2:
            log(f"Pipeline failed at Phase 2 ({success_count}/3 succeeded)", "ERROR")
            return False

    # Phase 3
    if state.phases["integrator"]["status"] != Status.SUCCESS.value:
        if not run_phase_3_integrator(state):
            log("Pipeline failed at Phase 3", "ERROR")
            return False

    # Phase 4
    passed, result = run_phase_4_auditor(state)

    elapsed = time.time() - start_time
    print_summary(state, elapsed)

    if passed:
        log(f"PIPELINE PASSED in {elapsed:.1f}s", "SUCCESS")
        return True
    else:
        log(f"PIPELINE FAILED ({result})", "ERROR")
        return False


def print_status(feature: str = None):
    """Print current status"""
    state = load_state()

    if not state:
        print("No active pipeline found.")
        print(f"Start one with: python {sys.argv[0]} \"feature-name\" \"description\"")
        return

    print(f"\n{'═' * 60}")
    print(f"Pipeline: {state.feature}")
    print(f"Description: {state.description}")
    print(f"Started: {state.started_at}")
    print(f"Ralph Mode: {'Yes' if state.ralph_mode else 'No'}")
    print(f"{'═' * 60}")

    for phase, data in state.phases.items():
        status = data.get("status", "pending")
        icon = {"pending": "⏳", "running": "🔄", "success": "✅", "failed": "❌", "iterating": "🔄"}.get(status, "❓")
        print(f"  {icon} {phase.upper()}: {status}")

    print(f"{'═' * 60}\n")


def main():
    """Main entry point"""
    print(f"""
{Colors.BOLD}╔══════════════════════════════════════════════════════════════════╗
║     Orchestrator v2 - Ralph Optimized                            ║
║     Fresh Context • File-Based State • 70% Less Tokens           ║
╚══════════════════════════════════════════════════════════════════╝{Colors.END}
    """)

    parser = argparse.ArgumentParser(description="Diamond Architecture Orchestrator v2")
    parser.add_argument("feature", nargs="?", help="Feature name")
    parser.add_argument("description", nargs="?", help="Feature description")
    parser.add_argument("--resume", action="store_true", help="Resume existing pipeline")
    parser.add_argument("--status", action="store_true", help="Show pipeline status")
    parser.add_argument("--ralph", action="store_true", help="Use Ralph loop mode (iterate until success)")

    args = parser.parse_args()

    if args.status:
        print_status(args.feature)
        return

    if args.resume:
        if not args.feature:
            log("Please provide feature name to resume", "ERROR")
            sys.exit(1)
        state = load_state()
        if state:
            success = run_pipeline(state.feature, state.description, state.ralph_mode, resume=True)
            sys.exit(0 if success else 1)
        else:
            log("No pipeline to resume", "ERROR")
            sys.exit(1)

    if args.feature and args.description:
        feature = args.feature.replace(" ", "-").lower()
        success = run_pipeline(feature, args.description, ralph_mode=args.ralph)
        sys.exit(0 if success else 1)

    # Show help
    print("""
Usage:
    python orchestrator_v2.py "feature-name" "Description of feature"
    python orchestrator_v2.py "feature-name" "Description" --ralph    # With Ralph loops
    python orchestrator_v2.py --resume                                # Resume pipeline
    python orchestrator_v2.py --status                                # Show status

Examples:
    python orchestrator_v2.py "user-avatar" "Add avatar upload to profiles"
    python orchestrator_v2.py "dark-mode" "Implement dark mode toggle" --ralph

Key Improvements over v1:
    - Fresh context per agent (no context pollution)
    - State stored in files (not LLM memory)
    - Minimal prompts (no full CLAUDE.md)
    - Ralph mode for iterative success
    - ~70% less token usage
    """)


if __name__ == "__main__":
    main()
