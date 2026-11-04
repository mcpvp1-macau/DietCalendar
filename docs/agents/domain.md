# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root — **does not exist yet**. This repo keeps its vocabulary in `docs/PROJECT_MAP.md` (structure) and `docs/DECISIONS.md` (settled technical decisions). Read those instead until a `GLOSSARY.md` is created.
- **`docs/adr/`** — **does not exist yet**. Settled decisions live in `docs/DECISIONS.md` as a flat list; treat each numbered entry there as an ADR and cite it the same way (`Contradicts DECISIONS §12, but …`).

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The `domain-modeling` skill (reached via `grill-with-docs` and `improve-codebase-architecture`) creates them lazily when terms or decisions actually get resolved.

## File structure

Single-context repo. Current layout:

```
/
├── app/                     ← FastAPI backend + static frontend
├── data/                    ← NOT in this repo tree (see below)
├── docs/
│   ├── PROJECT_MAP.md       ← structural map; read first
│   ├── DECISIONS.md         ← settled decisions (acts as ADRs today)
│   ├── PLAN.md, RUNBOOK.md  ← plan and operations
│   ├── agents/              ← agent-skill configuration (this dir)
│   └── *.md                 ← seed audits, evaluations, PRDs
├── scripts/  tests/  tools/
└── docs/adr/                ← would be created by domain-modeling when needed
```

**The runtime data lives outside this tree** at `~/Documents/DietCalendar/data/` (SQLite db, photos, backups). Never read or write it as if it were source; scripts take it via `DATA_DIR` or explicit `--db`.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as it appears in `docs/PROJECT_MAP.md` and the code. Established vocabulary in this project:

| Term | Means |
|---|---|
| **meal** | one eating event; owns items and photos |
| **item** | one food line inside a meal (grams + method + macros) |
| **foods** | the seed table (1030 rows, USDA/EST sourced per 100 g) |
| **pantry** | user's own foods, per 100 g |
| **rough** | category-baseline estimate used when no seed food matches |
| **per100** | the per-100 g base that makes an item rescale with grams |
| **badge** | 粗估 / 手动 / 已改 / 低置信 marker on an item row |
| **oil_mode** | auto / manual / off — the cooking-oil policy for a meal |

Don't drift to synonyms the project doesn't use ("dish" for meal, "ingredient" for item, "recipe library" for foods).

If the concept you need isn't in this table, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing entry in `docs/DECISIONS.md`, surface it explicitly rather than silently overriding:

> _Contradicts DECISIONS (single-user passcode auth), but worth reopening because…_
