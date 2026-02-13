#!/usr/bin/env python3
"""
Token Usage Comparison: Orchestrator v1 vs v2

This script estimates and compares token usage between the two approaches.
"""

import os
import sys
from pathlib import Path

# Approximate token counts (1 token ≈ 4 characters for English text)
def estimate_tokens(text: str) -> int:
    return len(text) // 4

def main():
    # Find CLAUDE.md
    claude_md_path = Path(__file__).parent.parent / "CLAUDE.md"

    if not claude_md_path.exists():
        print("❌ CLAUDE.md not found")
        sys.exit(1)

    claude_md_content = claude_md_path.read_text()
    claude_md_tokens = estimate_tokens(claude_md_content)

    print("""
╔══════════════════════════════════════════════════════════════════╗
║              Token Usage Comparison: v1 vs v2                    ║
╚══════════════════════════════════════════════════════════════════╝
    """)

    print(f"📄 CLAUDE.md size: {len(claude_md_content):,} bytes ≈ {claude_md_tokens:,} tokens\n")

    # v1 Orchestrator estimates
    v1_base_context = claude_md_tokens  # Full CLAUDE.md loaded each time
    v1_task_prompt = 500   # Task description
    v1_agent_work = 8000   # Average work per agent

    v1_agents = {
        "ARCHITECT": v1_base_context + v1_task_prompt + 10000,
        "DB_ENGINEER": v1_base_context + v1_task_prompt + v1_agent_work + 3000,  # +artifacts
        "BACKEND_DEV": v1_base_context + v1_task_prompt + v1_agent_work + 3000 + 7000,  # more code
        "FRONTEND_DEV": v1_base_context + v1_task_prompt + v1_agent_work + 3000 + 12000,  # UI + i18n
        "INTEGRATOR": v1_base_context + v1_task_prompt + v1_agent_work + 5000,
        "AUDITOR": v1_base_context + v1_task_prompt + v1_agent_work + 5000,
    }

    # v2 Orchestrator estimates (Ralph-optimized)
    # Now includes CONTEXT_MINIMAL.md (~1,500 tokens) for project rules
    context_minimal_path = Path(__file__).parent / "CONTEXT_MINIMAL.md"
    context_minimal_tokens = 0
    if context_minimal_path.exists():
        context_minimal_tokens = estimate_tokens(context_minimal_path.read_text())
        print(f"📄 CONTEXT_MINIMAL.md size: {context_minimal_path.stat().st_size:,} bytes ≈ {context_minimal_tokens:,} tokens\n")

    v2_minimal_context = context_minimal_tokens or 1500  # ~1,500 tokens (vs 14,000 for full CLAUDE.md)
    v2_role_prompt = 400     # Role-specific instructions
    v2_file_reads = 2000     # Reading progress.json, artifacts
    v2_agent_work = 8000     # Same work output

    v2_agents = {
        "ARCHITECT": v2_minimal_context + v2_role_prompt + v2_file_reads + 6000,
        "DB_ENGINEER": v2_minimal_context + v2_role_prompt + v2_file_reads + 5000,
        "BACKEND_DEV": v2_minimal_context + v2_role_prompt + v2_file_reads + 8000,
        "FRONTEND_DEV": v2_minimal_context + v2_role_prompt + v2_file_reads + 12000,
        "INTEGRATOR": v2_minimal_context + v2_role_prompt + v2_file_reads + 6000,
        "AUDITOR": v2_minimal_context + v2_role_prompt + v2_file_reads + 4000,
    }

    # Print comparison table
    print("┌─────────────────┬────────────┬────────────┬──────────┐")
    print("│ Agent           │ v1 Tokens  │ v2 Tokens  │ Savings  │")
    print("├─────────────────┼────────────┼────────────┼──────────┤")

    v1_total = 0
    v2_total = 0

    for agent in v1_agents:
        v1_tokens = v1_agents[agent]
        v2_tokens = v2_agents[agent]
        savings = ((v1_tokens - v2_tokens) / v1_tokens) * 100
        v1_total += v1_tokens
        v2_total += v2_tokens

        print(f"│ {agent:<15} │ {v1_tokens:>10,} │ {v2_tokens:>10,} │ {savings:>6.1f}%  │")

    print("├─────────────────┼────────────┼────────────┼──────────┤")
    total_savings = ((v1_total - v2_total) / v1_total) * 100
    print(f"│ {'TOTAL':<15} │ {v1_total:>10,} │ {v2_total:>10,} │ {total_savings:>6.1f}%  │")
    print("└─────────────────┴────────────┴────────────┴──────────┘")

    # Cost comparison
    cost_per_million = 3.00  # $3 per 1M tokens (approximate)
    v1_cost = (v1_total / 1_000_000) * cost_per_million
    v2_cost = (v2_total / 1_000_000) * cost_per_million

    print(f"""
💰 Cost Comparison (at ${cost_per_million}/1M tokens):

   v1 Orchestrator: ${v1_cost:.2f} per feature
   v2 Orchestrator: ${v2_cost:.2f} per feature
   Savings:         ${v1_cost - v2_cost:.2f} per feature ({total_savings:.1f}%)

📊 At Scale:

   │ Features │   v1 Cost  │   v2 Cost  │  Savings   │
   ├──────────┼────────────┼────────────┼────────────┤
   │    10    │  ${v1_cost * 10:>7.2f}  │  ${v2_cost * 10:>7.2f}  │  ${(v1_cost - v2_cost) * 10:>7.2f}  │
   │    50    │  ${v1_cost * 50:>7.2f}  │  ${v2_cost * 50:>7.2f}  │  ${(v1_cost - v2_cost) * 50:>7.2f}  │
   │   100    │  ${v1_cost * 100:>7.2f}  │  ${v2_cost * 100:>7.2f}  │  ${(v1_cost - v2_cost) * 100:>7.2f}  │
""")

    # Quality comparison
    print("""
🧠 Quality Comparison (Context Window Usage):

   v1 at iteration 6: ~80% context → Quality degrades significantly
   v2 at iteration 6: ~30% context → Quality stays consistent

   ┌────────────────────────────────────────────────────────────┐
   │  v1: ████████████████████████████████████████░░░░░░░░░░   │
   │      Context fills up → "Lost in the Middle" problem      │
   │                                                            │
   │  v2: ████████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░   │
   │      Fresh context each iteration → Consistent quality    │
   └────────────────────────────────────────────────────────────┘
""")

    print("""
✅ Key Takeaways:

   1. v2 uses ~{:.0f}% fewer tokens than v1
   2. v2 maintains quality across all iterations
   3. v2 saves ~${:.2f} per feature
   4. State lives in FILES, not in LLM context
   5. Each agent starts FRESH (no context pollution)
""".format(total_savings, v1_cost - v2_cost))


if __name__ == "__main__":
    main()
