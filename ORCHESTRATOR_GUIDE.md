# Orchestrator & Ralph Loop Guide

Vollständige Anleitung für autonome AI-Entwicklungsworkflows mit Claude Code.

---

## Übersicht: Welches Tool wann?

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ENTSCHEIDUNGSBAUM                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Was willst du machen?                                                      │
│  │                                                                          │
│  ├─► Komplettes Feature (DB + API + Frontend + Tests)                       │
│  │   └─► Orchestrator v3 mit --ralph                                        │
│  │       python orchestrator_v3.py "feature" "Beschreibung" --ralph         │
│  │                                                                          │
│  ├─► Einzelne Aufgabe iterativ lösen (Bug fix, Refactoring)                 │
│  │   └─► /ralph-loop Plugin (in Claude Code)                                │
│  │       /ralph-loop "Task" --max-iterations 10                             │
│  │                                                                          │
│  ├─► Schneller einmaliger Task                                              │
│  │   └─► Normales Claude Code                                               │
│  │       claude -p "Mach X"                                                 │
│  │                                                                          │
│  └─► Overnight/Unbeaufsichtigt                                              │
│      └─► Orchestrator v3 mit --ralph (hat Graceful Limit Handling)          │
│          python orchestrator_v3.py "feature" "Beschreibung" --ralph         │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Orchestrator v3 (Diamond Architecture)

### Was ist es?
Ein Python-Script das 6 spezialisierte Agents koordiniert um komplette Features zu bauen.

### Architektur

```
                    ┌─────────────────┐
                    │   ARCHITECT     │  Phase 1: Design
                    │  Spezifikation  │
                    └────────┬────────┘
                             │
       ┌─────────────────────┼─────────────────────┐
       ▼                     ▼                     ▼
┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│ DB_ENGINEER │      │ BACKEND_DEV │      │FRONTEND_DEV │  Phase 2: Build
│  Migrations │      │ API Routes  │      │ Components  │  (Parallel)
└──────┬──────┘      └──────┬──────┘      └──────┬──────┘
       │                    │                    │
       └────────────────────┼────────────────────┘
                            ▼
                    ┌─────────────────┐
                    │   INTEGRATOR    │  Phase 3: Connect
                    │  Zusammenführen │
                    └────────┬────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │    AUDITOR      │  Phase 4: Quality
                    │  Final Check    │
                    └─────────────────┘
```

### Wann verwenden?
- ✅ Neue Features die DB + API + Frontend brauchen
- ✅ Grössere Refactorings über mehrere Schichten
- ✅ Overnight Runs (hat Rate Limit Handling)
- ❌ Nicht für kleine Bug-Fixes
- ❌ Nicht für einzelne Datei-Änderungen

### Befehle

```bash
# Normaler Modus (1 Iteration pro Agent)
python orchestrator-v2/orchestrator_v3.py "feature-name" "Feature Beschreibung"

# Ralph Modus (bis zu 10 Iterationen pro Agent)
python orchestrator-v2/orchestrator_v3.py "feature-name" "Feature Beschreibung" --ralph

# Status prüfen
python orchestrator-v2/orchestrator_v3.py --status

# Nach Pause/Rate-Limit weitermachen
python orchestrator-v2/orchestrator_v3.py --resume
```

### Beispiel: Neues Feature

```bash
python orchestrator-v2/orchestrator_v3.py "user-achievements" \
  "Add achievement badges to user profiles. Users earn badges for:
   - First post (welcome badge)
   - 10 posts (active member)
   - 100 likes received (popular)
   Include badge display on profile page." \
  --ralph
```

### Output-Dateien

```
.pipeline/
├── state.json              # Pipeline-Status
├── progress.json           # Was jeder Agent gemacht hat
├── artifacts/
│   ├── API_CONTRACT.md     # API Spezifikation
│   ├── SCHEMA.sql          # DB Migrationen
│   ├── FEATURE_SPEC.md     # UI Requirements
│   ├── DECISIONS.md        # Architektur-Entscheidungen
│   ├── WARNINGS.md         # Warnungen für Agents
│   └── TASK_ASSIGNMENTS.md # Tasks pro Agent
├── logs/
│   └── *.log               # Logs pro Agent
└── AUDIT_RESULT.md         # Finales Audit-Ergebnis
```

### Token-Verbrauch
- **Ohne Ralph**: ~175k tokens (1 Iteration pro Agent)
- **Mit Ralph**: ~300-500k tokens (mehrere Iterationen)
- **Max 5x Plan Limit**: ~3-4M tokens pro 5h Fenster

---

## 2. Ralph Loop Plugin (für tägliche Arbeit)

### Was ist es?
Offizielles Anthropic Plugin das Claude Code in einer Schleife laufen lässt bis die Aufgabe erledigt ist.

### Installation

```bash
# Einmalig installieren
claude plugin install ralph-loop@claude-plugins-official

# Verifizieren
claude plugin list
```

**Wichtig**: Nach Installation Claude Code neu starten!

### Wann verwenden?
- ✅ Einzelne Tasks iterativ lösen
- ✅ Bug-Fixes die mehrere Versuche brauchen
- ✅ Tests zum Laufen bringen
- ✅ Refactoring einer Komponente
- ❌ Nicht für Multi-Layer Features (nutze Orchestrator)
- ❌ Nicht für Tasks ohne klare Erfolgskriterien

### Befehle (in Claude Code)

```bash
# Einfacher Loop
/ralph-loop "Fix the TypeScript errors in src/components" --max-iterations 10

# Mit Completion Promise
/ralph-loop "Make all tests pass. Output <promise>DONE</promise> when complete" \
  --completion-promise "DONE" \
  --max-iterations 20

# Loop abbrechen
/cancel-ralph
```

### Beispiel: Bug Fix

```bash
/ralph-loop "Fix the authentication bug where users get logged out randomly.

Steps:
1. Identify the cause in src/lib/auth
2. Implement fix
3. Add test case
4. Run tests
5. Output <promise>FIXED</promise> when done" \
  --completion-promise "FIXED" \
  --max-iterations 15
```

### Beispiel: Tests fixen

```bash
/ralph-loop "Make all tests in src/__tests__/api pass.

For each failing test:
1. Read the test to understand what it expects
2. Fix the implementation
3. Run tests again
4. Repeat until green

Output <promise>ALL_GREEN</promise> when all tests pass" \
  --completion-promise "ALL_GREEN" \
  --max-iterations 30
```

### Best Practices

1. **Immer `--max-iterations` setzen** - Verhindert Endlosschleifen
2. **Klare Erfolgskriterien** - Was bedeutet "fertig"?
3. **Completion Promise nutzen** - Automatischer Stop bei Erfolg
4. **Escape Hatch im Prompt** - Was tun wenn stuck?

```bash
# Gutes Prompt-Template
/ralph-loop "Task: [Beschreibung]

Success criteria:
- [ ] Criterion 1
- [ ] Criterion 2
- [ ] Tests pass

If stuck after 10 iterations:
- Document what's blocking
- List attempted solutions
- Output <promise>BLOCKED</promise>

When complete, output <promise>DONE</promise>" \
  --completion-promise "DONE" \
  --max-iterations 20
```

---

## 3. Standalone Ralph Script (Alternative)

### Was ist es?
Ein einfaches Python-Script für Ralph-Loops ohne das Plugin.

### Wann verwenden?
- Wenn das Plugin nicht funktioniert
- Für automatisierte CI/CD Pipelines
- Wenn du mehr Kontrolle brauchst

### Befehle

```bash
# Einfacher Loop
python orchestrator-v2/ralph.py "Fix the login bug"

# Mit mehr Iterationen
python orchestrator-v2/ralph.py "Refactor the API" --max 10

# Mit Stop-Bedingung
python orchestrator-v2/ralph.py "Make tests pass" --until "All tests passed"

# Status prüfen
python orchestrator-v2/ralph.py --status

# Progress löschen
python orchestrator-v2/ralph.py --clean
```

---

## 4. Vergleich: Wann was nutzen?

| Szenario | Tool | Begründung |
|----------|------|------------|
| Neues Feature (DB+API+UI) | Orchestrator v3 --ralph | Koordiniert alle Schichten |
| Bug in einer Datei | /ralph-loop | Einfach, schnell |
| Tests fixen | /ralph-loop | Klares Erfolgskriterium |
| Overnight Feature | Orchestrator v3 --ralph | Hat Graceful Stop |
| Overnight Bug-Fixes | /ralph-loop + max-iterations | Einfacher, weniger Tokens |
| Quick one-shot Task | Normales Claude | Kein Loop nötig |
| Refactoring (1 Komponente) | /ralph-loop | Iterativ verbessern |
| Refactoring (System-weit) | Orchestrator v3 | Mehrere Agents koordiniert |

---

## 5. Overnight Runs

### Empfehlungen

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         OVERNIGHT RUN CHECKLISTE                            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ✅ Max-Iterations/Safety-Limit gesetzt                                     │
│  ✅ Klare Erfolgskriterien definiert                                        │
│  ✅ Escape-Hatch im Prompt (was tun wenn stuck)                             │
│  ✅ Git Branch erstellt (nicht auf main arbeiten!)                          │
│  ✅ Keine Secrets im Prompt                                                 │
│                                                                             │
│  📊 Token-Budget (Max 5x Plan):                                             │
│     ~3-4M tokens pro 5h Fenster                                             │
│     Orchestrator + Ralph: ~300-500k pro Feature                             │
│     = Mehrere Features pro Nacht möglich                                    │
│                                                                             │
│  ⚠️  Was passiert bei Rate Limit:                                           │
│     1. Claude gibt Error zurück                                             │
│     2. Orchestrator/Plugin erkennt "rate limit"                             │
│     3. State wird gespeichert als PAUSED                                    │
│     4. Morgens: --resume oder neue Session                                  │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Beispiel: Overnight mit Orchestrator

```bash
# Abends starten
python orchestrator-v2/orchestrator_v3.py "notification-system" \
  "Implement push notifications:
   - DB: notification_settings, notifications tables
   - API: CRUD endpoints, mark as read
   - Frontend: NotificationBell component, NotificationList
   - Real-time updates via Supabase subscriptions" \
  --ralph

# Morgens prüfen
python orchestrator-v2/orchestrator_v3.py --status

# Falls PAUSED: weitermachen
python orchestrator-v2/orchestrator_v3.py --resume
```

### Beispiel: Overnight mit Ralph Plugin

```bash
# In Claude Code
/ralph-loop "Implement the following features for the booking system:

1. Calendar view for available slots
2. Booking form with validation
3. Confirmation email sending
4. Tests for all components

Work through each feature sequentially.
Run tests after each implementation.
Fix any failures before moving on.

Output <promise>BOOKING_COMPLETE</promise> when all features work." \
  --completion-promise "BOOKING_COMPLETE" \
  --max-iterations 50
```

---

## 6. Troubleshooting

### Problem: Ralph Loop startet nicht

```bash
# Plugin installiert?
claude plugin list

# Nicht installiert? Installieren:
claude plugin install ralph-loop@claude-plugins-official

# Claude Code neu starten!
exit
claude
```

### Problem: Orchestrator findet keine Agents

```bash
# Prüfen ob claude CLI funktioniert
claude --version

# Test-Aufruf
claude -p "Say hello" --max-turns 1
```

### Problem: Rate Limit während Run

```bash
# Orchestrator: Status prüfen
python orchestrator-v2/orchestrator_v3.py --status

# Falls PAUSED: Morgen weitermachen
python orchestrator-v2/orchestrator_v3.py --resume

# Ralph Plugin: Neue Session starten
# Der Loop wurde automatisch gestoppt
```

### Problem: Loop hängt

```bash
# Ralph Plugin abbrechen
/cancel-ralph

# Orchestrator: Ctrl+C und dann
python orchestrator-v2/orchestrator_v3.py --status
```

---

## 7. Token-Optimierung

### Warum Token wichtig sind

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  "Lost in the Middle" Problem                                               │
│                                                                             │
│  Bei >80% Context-Auslastung sinkt die Qualität drastisch!                  │
│                                                                             │
│  ████████████████████████████████████████░░░░░░░░░░  80%                    │
│                                          ↑                                  │
│                              Hier beginnt Qualitätsverlust                  │
│                                                                             │
│  Ralph löst das durch FRESH CONTEXT pro Iteration:                          │
│  Iteration 1: ████████████░░░░░░░░░░░░░░░░░░░░░░░░  30% → Hohe Qualität    │
│  Iteration 2: ████████████░░░░░░░░░░░░░░░░░░░░░░░░  30% → Hohe Qualität    │
│  Iteration 3: ████████████░░░░░░░░░░░░░░░░░░░░░░░░  30% → Hohe Qualität    │
│                                                                             │
│  Jede Iteration startet FRISCH, State lebt in DATEIEN.                      │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Tipps

1. **Klare, fokussierte Prompts** - Weniger Context = bessere Qualität
2. **State in Dateien** - Nicht im Prompt wiederholen
3. **Progress-Files nutzen** - Agent liest eigene Historie aus Dateien
4. **Iterations begrenzen** - Lieber neu starten als ewig loopen

---

## 8. Referenz

### Dateien

| Datei | Beschreibung |
|-------|--------------|
| `orchestrator_v3.py` | Haupt-Orchestrator (Diamond Architecture) |
| `ralph.py` | Standalone Ralph Script |
| `compare_tokens.py` | Token-Verbrauch Vergleich |
| `INFORMATION_FLOW.md` | Wie Agents Informationen teilen |
| `.pipeline/` | Output-Verzeichnis des Orchestrators |

### Links

- [Anthropic Plugins](https://github.com/anthropics/claude-plugins-official)
- [Ralph Wiggum Technique](https://ghuntley.com/ralph/)
- [Claude Code Docs](https://docs.anthropic.com/en/docs/claude-code)

---

*Letzte Aktualisierung: 2026-01-28*
