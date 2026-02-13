#!/usr/bin/env python3
"""
Ralph Loop - Simple autonomous iteration for daily tasks
=========================================================

Usage:
    python ralph.py "Fix the login bug in auth.ts"
    python ralph.py "Add dark mode toggle" --max 5
    python ralph.py "Refactor the API routes" --until "build passes"

How it works:
    1. Runs Claude Code with your task
    2. Checks if task is complete (via progress file or success criteria)
    3. If not complete, runs again with fresh context
    4. Repeats until complete or max iterations reached
"""

import subprocess
import sys
import time
import json
import argparse
from pathlib import Path
from datetime import datetime

# Configuration
DEFAULT_MAX_ITERATIONS = 5
PROGRESS_FILE = ".ralph_progress.json"
TIMEOUT_SECONDS = 300  # 5 minutes per iteration

# Rate limit detection
RATE_LIMIT_PATTERNS = [
    "rate limit", "rate_limit", "too many requests",
    "429", "quota exceeded", "usage limit"
]

# Colors
class C:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    END = '\033[0m'


def log(msg: str, level: str = "INFO"):
    timestamp = datetime.now().strftime("%H:%M:%S")
    colors = {"INFO": C.CYAN, "OK": C.GREEN, "WARN": C.YELLOW, "ERR": C.RED}
    icons = {"INFO": "ℹ️ ", "OK": "✅", "WARN": "⚠️ ", "ERR": "❌"}
    print(f"{colors.get(level, '')}{timestamp} {icons.get(level, '')} {msg}{C.END}")


def load_progress() -> dict:
    try:
        return json.loads(Path(PROGRESS_FILE).read_text())
    except:
        return {"iterations": 0, "status": "pending", "history": []}


def save_progress(data: dict):
    Path(PROGRESS_FILE).write_text(json.dumps(data, indent=2))


def is_rate_limited(output: str) -> bool:
    lower = output.lower()
    return any(p in lower for p in RATE_LIMIT_PATTERNS)


def run_claude(task: str, iteration: int) -> tuple[bool, str]:
    """Run Claude Code with fresh context"""

    prompt = f"""{task}

---
Iteration: {iteration}
Progress file: {PROGRESS_FILE}

When you complete the task successfully, update {PROGRESS_FILE}:
```json
{{
  "status": "complete",
  "iterations": {iteration},
  "result": "Brief description of what was done"
}}
```

If you need more iterations, set status to "in_progress" with notes about what's left.
"""

    log(f"Iteration {iteration}...", "INFO")

    try:
        result = subprocess.run(
            ["claude", "-p", prompt, "--dangerously-skip-permissions"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS
        )

        output = f"{result.stdout}\n{result.stderr}"

        # Check for rate limit
        if is_rate_limited(output):
            log("Rate limit detected - pausing", "WARN")
            progress = load_progress()
            progress["status"] = "paused"
            progress["paused_at"] = datetime.now().isoformat()
            save_progress(progress)
            return False, "rate_limit"

        if result.returncode != 0:
            log(f"Claude returned error: {result.stderr[:100]}", "ERR")
            return False, result.stderr

        return True, result.stdout

    except subprocess.TimeoutExpired:
        log(f"Timeout after {TIMEOUT_SECONDS}s", "WARN")
        return False, "timeout"
    except Exception as e:
        log(f"Error: {e}", "ERR")
        return False, str(e)


def ralph_loop(task: str, max_iterations: int, until: str = None):
    """Main Ralph loop - iterate until complete"""

    print(f"""
{C.BOLD}╔════════════════════════════════════════════════╗
║  Ralph Loop - Fresh Context Each Iteration     ║
╚════════════════════════════════════════════════╝{C.END}

Task: {task}
Max iterations: {max_iterations}
""")

    # Initialize progress
    progress = load_progress()
    if progress.get("status") == "complete":
        log("Task already complete! Delete .ralph_progress.json to restart.", "OK")
        return True

    if progress.get("status") == "paused":
        log(f"Resuming from pause (was at iteration {progress.get('iterations', 0)})", "INFO")

    start_iteration = progress.get("iterations", 0) + 1

    for i in range(start_iteration, max_iterations + 1):
        success, output = run_claude(task, i)

        if output == "rate_limit":
            print(f"""
{C.YELLOW}═══════════════════════════════════════════════════
⏸️  PAUSED - Rate limit reached

To resume later:
    python ralph.py "{task}"

Progress saved in {PROGRESS_FILE}
═══════════════════════════════════════════════════{C.END}
""")
            return False

        # Check progress file
        progress = load_progress()
        progress["iterations"] = i
        progress["history"].append({
            "iteration": i,
            "timestamp": datetime.now().isoformat(),
            "success": success
        })
        save_progress(progress)

        if progress.get("status") == "complete":
            log(f"Task complete after {i} iterations!", "OK")
            print(f"\nResult: {progress.get('result', 'No description')}")
            return True

        # Custom completion check
        if until and until.lower() in output.lower():
            log(f"Found '{until}' - marking complete", "OK")
            progress["status"] = "complete"
            save_progress(progress)
            return True

        if i < max_iterations:
            log("Not complete yet, starting next iteration...", "INFO")
            time.sleep(2)  # Small delay between iterations

    log(f"Max iterations ({max_iterations}) reached", "WARN")
    return False


def main():
    parser = argparse.ArgumentParser(
        description="Ralph Loop - Autonomous task iteration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python ralph.py "Fix the TypeScript errors in src/components"
    python ralph.py "Add user authentication" --max 10
    python ralph.py "Make all tests pass" --until "All tests passed"
    python ralph.py --status
    python ralph.py --clean
        """
    )

    parser.add_argument("task", nargs="?", help="The task for Claude to complete")
    parser.add_argument("--max", type=int, default=DEFAULT_MAX_ITERATIONS,
                        help=f"Max iterations (default: {DEFAULT_MAX_ITERATIONS})")
    parser.add_argument("--until", type=str, help="Stop when this text appears in output")
    parser.add_argument("--status", action="store_true", help="Show current progress")
    parser.add_argument("--clean", action="store_true", help="Clear progress and start fresh")

    args = parser.parse_args()

    if args.status:
        progress = load_progress()
        print(f"""
{C.BOLD}Ralph Progress{C.END}
═══════════════
Status: {progress.get('status', 'none')}
Iterations: {progress.get('iterations', 0)}
""")
        if progress.get('paused_at'):
            print(f"Paused at: {progress['paused_at']}")
        if progress.get('result'):
            print(f"Result: {progress['result']}")
        return

    if args.clean:
        if Path(PROGRESS_FILE).exists():
            Path(PROGRESS_FILE).unlink()
            log("Progress cleared", "OK")
        else:
            log("No progress file to clear", "INFO")
        return

    if not args.task:
        parser.print_help()
        return

    success = ralph_loop(args.task, args.max, args.until)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
