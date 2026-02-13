# Orchestrator v3 - Information Flow

## 🔑 Kernprinzip

```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                         │
│  Claude Code lädt CLAUDE.md AUTOMATISCH für jeden Agent                 │
│  ════════════════════════════════════════════════════                   │
│                                                                         │
│  Das bedeutet:                                                          │
│  ✅ Alle Agents haben bereits ALLE Projekt-Regeln                       │
│  ❌ Wir können das nicht verhindern (14k tokens pro Agent)              │
│                                                                         │
│  ABER: ARCHITECT kann FOKUSSIERUNG bieten durch:                        │
│  • Entscheidungen (WARUM so?)                                          │
│  • Warnungen (WORAUF aufpassen?)                                       │
│  • Task-Zuweisungen (WER macht WAS?)                                   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

## 📊 Information Flow Diagramm

```
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│  PHASE 1: ARCHITECT                                                      │
│  ══════════════════                                                      │
│                                                                          │
│  Bekommt automatisch:                                                    │
│  ├── CLAUDE.md (14k tokens) ← Von Claude Code                           │
│  └── Git Status                                                          │
│                                                                          │
│  Liest selbst:                                                           │
│  └── src/types/database-v2.ts (existierendes Schema)                    │
│                                                                          │
│  Erstellt in .pipeline/artifacts/:                                       │
│  ├── API_CONTRACT.md      ← Exakte API Spezifikation                    │
│  ├── SCHEMA.sql           ← Datenbank-Änderungen                        │
│  ├── FEATURE_SPEC.md      ← UI/UX Anforderungen                         │
│  │                                                                       │
│  ├── DECISIONS.md         ← WARUM so designed? (für Fokus)              │
│  ├── WARNINGS.md          ← WORAUF aufpassen? (pro Agent)               │
│  └── TASK_ASSIGNMENTS.md  ← WER macht WAS? (spezifische Tasks)          │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│  PHASE 2: BUILDERS (Parallel)                                            │
│  ════════════════════════════                                            │
│                                                                          │
│  Jeder Builder bekommt automatisch:                                      │
│  ├── CLAUDE.md (14k tokens) ← Alle Regeln bereits vorhanden!            │
│  └── Git Status                                                          │
│                                                                          │
│  Jeder Builder liest ARCHITECT's Dateien:                                │
│                                                                          │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐          │
│  │  DB_ENGINEER    │  │  BACKEND_DEV    │  │  FRONTEND_DEV   │          │
│  │                 │  │                 │  │                 │          │
│  │  Liest:         │  │  Liest:         │  │  Liest:         │          │
│  │  • SCHEMA.sql   │  │  • API_CONTRACT │  │  • FEATURE_SPEC │          │
│  │  • DECISIONS    │  │  • DECISIONS    │  │  • DECISIONS    │          │
│  │  • WARNINGS     │  │  • WARNINGS     │  │  • WARNINGS     │          │
│  │    (DB section) │  │    (BE section) │  │    (FE section) │          │
│  │  • TASKS        │  │  • TASKS        │  │  • TASKS        │          │
│  │    (DB tasks)   │  │    (BE tasks)   │  │    (FE tasks)   │          │
│  │                 │  │                 │  │                 │          │
│  │  Macht:         │  │  Macht:         │  │  Macht:         │          │
│  │  • Migrations   │  │  • API Routes   │  │  • Components   │          │
│  │  • db:types     │  │  • Zod Schemas  │  │  • Pages        │          │
│  │                 │  │                 │  │  • Translations │          │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘          │
│           │                    │                    │                    │
│           └────────────────────┼────────────────────┘                    │
│                                │                                         │
│                                ▼                                         │
│                    Updates: progress.json                                │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│  PHASE 3: INTEGRATOR                                                     │
│  ═══════════════════                                                     │
│                                                                          │
│  Bekommt: CLAUDE.md + Git Status (automatisch)                          │
│                                                                          │
│  Liest:                                                                  │
│  ├── WARNINGS.md (INTEGRATOR section)                                   │
│  ├── TASK_ASSIGNMENTS.md (was sollte gemacht werden?)                   │
│  └── progress.json (was wurde tatsächlich gemacht?)                     │
│                                                                          │
│  Macht:                                                                  │
│  ├── Verbindet Frontend mit echten APIs                                 │
│  ├── Fixt Type-Mismatches                                               │
│  ├── npm run build                                                       │
│  └── validate-translations.js                                            │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│  PHASE 4: AUDITOR                                                        │
│  ════════════════                                                        │
│                                                                          │
│  Bekommt: CLAUDE.md (alle Regeln zum Prüfen!)                           │
│                                                                          │
│  Prüft gegen:                                                            │
│  ├── CLAUDE.md Regeln (Security, i18n, etc.)                            │
│  ├── API_CONTRACT.md (Implementation korrekt?)                          │
│  └── DECISIONS.md (Entscheidungen befolgt?)                             │
│                                                                          │
│  Erstellt:                                                               │
│  └── AUDIT_RESULT.md (PASS / FAIL)                                      │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
```

## 📁 Dateistruktur nach Pipeline-Run

```
.pipeline/
├── state.json              ← Pipeline-Status
├── progress.json           ← Was jeder Agent gemacht hat
│
├── artifacts/
│   │
│   │  # Spezifikationen (von ARCHITECT)
│   ├── API_CONTRACT.md     ← Exakte API Specs
│   ├── SCHEMA.sql          ← DB Änderungen
│   ├── FEATURE_SPEC.md     ← UI Requirements
│   │
│   │  # Kontext-Sharing (von ARCHITECT für andere)
│   ├── DECISIONS.md        ← Warum-Entscheidungen
│   ├── WARNINGS.md         ← Aufpassen-Hinweise pro Agent
│   └── TASK_ASSIGNMENTS.md ← Spezifische Tasks pro Agent
│
├── logs/
│   ├── architect_1_*.log
│   ├── db_engineer_1_*.log
│   ├── backend_dev_1_*.log
│   ├── frontend_dev_1_*.log
│   ├── integrator_1_*.log
│   └── auditor_1_*.log
│
└── AUDIT_RESULT.md         ← Finales Ergebnis
```

## 🎯 Was ARCHITECT in DECISIONS.md schreibt

```markdown
# Architect Decisions

## Database Decisions
- Tabelle: `user_badges` (nicht `badges` - wegen user-Bezug)
- Spalte: `earned_at` TIMESTAMPTZ (nicht `earned_date` - Projekt-Konvention)
- Index auf `user_id` (Performance)

## API Decisions
- Endpoint: `POST /api/users/[userId]/badges` (RESTful)
- Response: `{ success: true, data: { badge: {...} } }`
- Pagination: offset/limit Pattern (wie andere Endpoints)

## Frontend Decisions
- Komponente: `BadgeDisplay` in `src/components/badges/`
- Translation Namespace: `badges` (neu)
- Reuse: `src/components/ui/Badge` als Basis
```

## ⚠️ Was ARCHITECT in WARNINGS.md schreibt

```markdown
# Warnings for Other Agents

## DB_ENGINEER
- ⚠️ Spalte `count` → immer `_count` suffix! (likes_count, badges_count)
- ⚠️ Tabelle `user_badges` hat FK zu `user_profiles`, nicht `users`

## BACKEND_DEV
- ⚠️ Supabase select: `.select('*, user_profiles(*)')` für Joins
- ⚠️ RLS ist aktiv - auth.uid() für User-Checks verwenden

## FRONTEND_DEV
- ⚠️ Ähnliche Komponente: `src/components/achievements/` - Patterns anschauen
- ⚠️ Translation: Nested objects! `{ badges: { title: "..." } }` nicht `badges.title`
- ⚠️ Import: `@/lib/i18n-hooks` NICHT `next-intl`!

## INTEGRATOR
- ⚠️ Badge-Icons kommen von API als URL - kein lokaler Import nötig
```

## 📋 Was ARCHITECT in TASK_ASSIGNMENTS.md schreibt

```markdown
# Task Assignments

## DB_ENGINEER
1. [ ] CREATE TABLE user_badges (id, user_id, badge_type, earned_at)
2. [ ] ADD RLS: Users can read own badges, admins can read all
3. [ ] RUN: npm run db:types

## BACKEND_DEV
1. [ ] GET /api/users/[userId]/badges - List user's badges
2. [ ] POST /api/users/[userId]/badges - Award badge (admin only)
3. [ ] Validation: badge_type must be from allowed list

## FRONTEND_DEV
1. [ ] BadgeDisplay component (shows single badge)
2. [ ] BadgeList component (shows all user badges)
3. [ ] Add to profile page: src/app/profile/[username]/page.tsx
4. [ ] Translations: badges.earned, badges.empty, badges.types.*
```

## ✅ Vorteile von v3

| Aspekt | Erklärung |
|--------|-----------|
| **Kein Sync-Problem** | Keine separate CONTEXT_MINIMAL.md die out-of-sync werden kann |
| **CLAUDE.md wird genutzt** | Agents haben bereits alle Regeln |
| **Fokussierung** | DECISIONS/WARNINGS heben das Wichtigste hervor |
| **Task-Klarheit** | Jeder Agent weiss genau was er tun soll |
| **Nachvollziehbar** | Entscheidungen sind dokumentiert |
