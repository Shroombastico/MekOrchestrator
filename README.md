# MekOrchestrator

Diamond Architecture Orchestrator for Claude Code - automates multi-agent feature development with parallel builders, smart context sharing, and quality gates.

## How It Works

```
Phase 1: ARCHITECT      → Designs the feature, creates specs & task assignments
Phase 2: BUILDERS (||)  → DB_ENGINEER + BACKEND_DEV + FRONTEND_DEV (parallel)
Phase 3: INTEGRATOR     → Wires everything together, runs build
Phase 4: AUDITOR        → Security check, contract verification, final audit
```

Each agent gets a fresh context with minimal prompts. State is shared via files, not LLM memory - so quality stays consistent even after 10+ iterations.

## Prerequisites

- **Python 3.8+** (no external dependencies - stdlib only)
- **Claude Code CLI** installed and authenticated (`claude` command must work)
- A project with a `CLAUDE.md` file (Claude Code reads this automatically for every agent)

## Installation

```bash
git clone https://github.com/Shroombastico/MekOrchestrator.git
```

That's it. No `pip install` needed.

## Usage

### Run from your project directory

Copy or symlink `orchestrator_v3.py` into your project, or call it with its full path:

```bash
# Basic usage
python /path/to/MekOrchestrator/orchestrator_v3.py "feature-name" "Description of the feature"

# With Ralph mode (auto-retry, recommended for complex features)
python /path/to/MekOrchestrator/orchestrator_v3.py "feature-name" "Description" --ralph

# Check status of current pipeline
python /path/to/MekOrchestrator/orchestrator_v3.py --status

# Resume after interruption or rate limit
python /path/to/MekOrchestrator/orchestrator_v3.py --resume
```

### Examples

```bash
# Simple feature
python orchestrator_v3.py "user-badges" "Add achievement badges to user profiles"

# Complex feature with Ralph loop
python orchestrator_v3.py "marketplace-escrow" "Implement escrow payment system for marketplace" --ralph

# Dark mode
python orchestrator_v3.py "dark-mode" "Implement dark mode toggle with system preference detection" --ralph
```

## What Gets Created

The orchestrator creates a `.pipeline/` directory in your project:

```
.pipeline/
├── state.json              # Pipeline status (for --resume)
├── progress.json           # What each agent accomplished
├── artifacts/
│   ├── API_CONTRACT.md     # API specification (from ARCHITECT)
│   ├── SCHEMA.sql          # Database changes (from ARCHITECT)
│   ├── FEATURE_SPEC.md     # UI requirements (from ARCHITECT)
│   ├── DECISIONS.md        # Why things were designed this way
│   ├── WARNINGS.md         # Gotchas for each agent
│   └── TASK_ASSIGNMENTS.md # Specific tasks per agent
├── logs/
│   ├── architect_1_*.log   # Agent execution logs
│   └── ...
└── AUDIT_RESULT.md         # Final audit (PASS/FAIL)
```

## Normal vs Ralph Mode

| Mode | When to Use | Iterations | Cost |
|------|-------------|------------|------|
| **Normal** | Simple features, clear requirements | 1 per agent | ~$0.18 |
| **Ralph** | Complex features, iterative refinement | Up to 10 per agent | Higher but better quality |

Ralph mode iterates each agent until `progress.json` shows `"status": "complete"`, with a fresh context every time (no context pollution).

## Rate Limit Handling

If Claude's API rate limit is hit, the pipeline **pauses gracefully** instead of crashing:

```
⏸️  RATE LIMIT REACHED - PIPELINE PAUSED

To resume tomorrow:
    python orchestrator_v3.py --resume
```

State is fully preserved - just `--resume` when your quota resets.

## Configuration

Edit the constants at the top of `orchestrator_v3.py`:

```python
AGENT_TIMEOUT = 900           # 15 minutes per agent
MAX_RALPH_ITERATIONS = 10     # Max retries in Ralph mode
RATE_LIMIT_RETRY_DELAY = 60   # Wait time on rate limit
```

## Customizing Agent Prompts

The agent prompts are defined in `ROLE_PROMPTS` inside `orchestrator_v3.py`. You can customize them for your project's specific needs (frameworks, conventions, etc.).

## Files Overview

| File | Description |
|------|-------------|
| `orchestrator_v3.py` | Main orchestrator (recommended) |
| `orchestrator_v2.py` | Previous version (for reference) |
| `ralph.py` | Ralph loop helper |
| `compare_tokens.py` | Token usage comparison tool |
| `ORCHESTRATOR_GUIDE.md` | Detailed guide on the architecture |
| `INFORMATION_FLOW.md` | How information flows between agents |

## Token Efficiency

v3 uses ~70% fewer tokens than naive approaches by keeping agent context minimal:

| Phase | Naive Approach | MekOrchestrator | Savings |
|-------|---------------|-----------------|---------|
| ARCHITECT | ~28k tokens | ~8k tokens | 71% |
| BUILDERS (3x) | ~106k tokens | ~35k tokens | 67% |
| INTEGRATOR | ~35k tokens | ~10k tokens | 71% |
| AUDITOR | ~33k tokens | ~8k tokens | 76% |
| **Total** | **~202k** | **~61k** | **70%** |

## Troubleshooting

**Agent not completing?**
- Check `.pipeline/logs/` for error details
- Try `--ralph` mode for automatic retries

**Pipeline stuck?**
- `python orchestrator_v3.py --status` to see where it stopped
- `python orchestrator_v3.py --resume` to continue

**State corruption?**
- Delete `.pipeline/` and restart

## Credits

Built on ideas from:
- [Geoffrey Huntley's Ralph Loop](https://ghuntley.com/loop/)
- [Lost in the Middle - Stanford Research](https://arxiv.org/abs/2307.03172)
- [Claude Code](https://claude.ai/claude-code) by Anthropic

## License

MIT
