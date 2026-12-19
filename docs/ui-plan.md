# UI Plan — SettleFlow

A design + build plan for the frontend. The goal is not "a dashboard that
calls the API" — it's an interface that makes the product's promise
visible: *two sides converge into agreement, and every outcome is
explainable*. That idea drives the palette, the motion system, and the
signature visualizations.

Benchmarks: Payaza's restraint, Misan/Bamboo's fintech polish, Linear's
density, Stripe's docs-grade clarity — then past them with the one thing
none of them have: a reconciliation engine rendered as a living graph.

---

## 1. Creative concept — "Convergence"

Every financial system is either a spreadsheet or a flowchart. SettleFlow's
truth is more specific: **records on the left meet records on the right and
turn green when they agree**. That metaphor scales everywhere:

- **Color** — internal records are cool (cyan), provider records are warm
  (violet), agreement is green, disagreement is amber→red. The palette is
  the product.
- **Motion** — the signature animation is a *settle*: elements glide from
  opposite edges and snap together. Cards in lists "settle" into place.
  Match edges draw themselves. Numbers tick to their final value and land
  with a soft settle-spring.
- **The hero WebGL scene** — two streams of glowing particles flow from
  opposite edges of the viewport, pair off mid-field, and turn green.
  It *is* the engine, visualized, running live in the background.

Everything below serves this concept. No generic blue admin theme.

---

## 2. Design tokens

### 2.1 Themes — dark-first, true light theme

The ops console is **dark-first** (ops teams live in it; dense data reads
better) with a fully-realized light theme — both driven by CSS custom
properties, persisted per user, `prefers-color-scheme` as the default.

### 2.2 Palette (dark theme — canonical)

| Token | Hex | Role |
|---|---|---|
| `bg-0` | `#06090F` | page background — near-black, cool ink |
| `bg-1` | `#0B1119` | app shell |
| `surface-1` | `#101927` | cards |
| `surface-2` | `#16202F` | raised cards, drawers |
| `surface-3` | `#1D2A3E` | hover / active |
| `border` | `#1E2B3F` | hairlines — 1px, never heavier |
| `border-strong` | `#2B3B54` | focus rings, emphasis |
| `text-1` | `#E8EEF7` | primary text |
| `text-2` | `#94A6BE` | secondary |
| `text-3` | `#5B6B83` | tertiary / placeholders |
| **Semantic side colors** |||
| `internal` | `#4CC9F0` | cyan — internal records, left lane |
| `provider` | `#9D8DF1` | violet — provider records, right lane |
| `matched` | `#3DDC97` | mint green — agreement (the brand green) |
| `warn` | `#FBBF24` | amber — potential match, low severity |
| `danger` | `#F97066` | soft red — high severity, errors |
| `accent` | `#3DDC97` | primary action = the matched green |
| `accent-2` | `#4CC9F0` | secondary action / links |

Outcome → color mapping (must stay consistent in every chart, badge, edge):

```
exact_match / fee_adjusted_match / group_match  -> matched  #3DDC97
potential_match                                  -> warn     #FBBF24
mismatch / amount_mismatch / fee_discrepancy     -> danger   #F97066
missing_settlement / partial / delayed           -> amber→red by severity
duplicates / unknown_provider                    -> provider-tinted warn
```

Gradients used sparingly and only where they mean something:
- **Brand gradient** `linear-gradient(120deg, #4CC9F0, #3DDC97)` — logo mark,
  primary CTAs on marketing pages only.
- **Convergence wash** `radial-gradient(ellipse at 30% 20%, rgba(76,201,240,.08), transparent 50%)`
  mirrored with violet on the right — hero/empty-state backgrounds.
- Mesh gradient page backdrop on public site only; portal stays flat for
  density.

Light theme derives mechanically (surfaces → `#FFFFFF`/`#F6F8FB`,
`text-1` → `#0B1119`, semantic hues kept, darkened ~10% for contrast).

### 2.3 Typography

| Use | Font | Notes |
|---|---|---|
| Display / UI | **Inter Tight** (variable) | tight tracking −0.02em at ≥24px; the 2026-neutral grotesk |
| Money, refs, code | **JetBrains Mono** | `tabular-nums` everywhere numbers align; refs like `RUN-000041` always mono |
| Marketing headline | Inter Tight 700, optical sizing | optional alt: Space Grotesk for more character |

Scale: 12 / 13 / 14 (base) / 16 / 20 / 24 / 32 / 40 / 56.
Density target: table rows 36–40px — ops console, not marketing spacing.

### 2.4 Shape, space, depth

- Radius: `6px` controls, `10px` cards, `14px` modals — squared-off,
  engineered feel, not bubbly.
- Spacing: 4px grid.
- Depth: almost no shadows in dark theme — layering via `surface-*` +
  hairline borders + a single soft ambient shadow on modals/drawers
  (`0 24px 64px rgba(0,0,0,.5)`).
- One textural detail: **subtle noise/grain overlay** (SVG feTurbulence,
  3% opacity) on hero + key surfaces — kills the flat-CSS look.

### 2.5 Motion tokens

```
ease-settle   cubic-bezier(0.16, 1, 0.3, 1)   — the signature decelerate-snap
ease-spring   spring(mass 0.8, stiffness 200, damping 22)
dur-fast      150ms  (hover, press)
dur-med       280ms  (cards, drawers)
dur-slow      500ms  (page transitions, hero choreography)
stagger       40–60ms between siblings
```

Rules: everything exits faster than it enters; never animate `top/left` —
transform/opacity only; every animation has a reduced-motion fallback.

---

## 3. Tech stack

| Concern | Choice | Why |
|---|---|---|
| Framework | **React 19 + Vite + TypeScript** | spec default, fast |
| Routing | **TanStack Router** | type-safe routes + search params (filters in URL = shareable views) |
| Data | **TanStack Query** | caching, retries, optimistic updates; matches REST surface |
| Styling | **Tailwind v4** + CSS vars for tokens | speed + theme switching |
| Components | **shadcn/ui** (copied-in, themed) | solid a11y primitives to restyle |
| Marketing motion | **GSAP + ScrollTrigger** | hero choreography, scroll-linked sections |
| UI motion | **Motion** (framer-motion) | layout/FLIP transitions, list reorder, drawers |
| Smooth scroll | **Lenis** | marketing pages only |
| WebGL | **react-three-fiber + custom shaders** | hero particle field; match-graph for large sets |
| Charts | **Recharts** (themed) or custom SVG | reports; keep consistent with tokens |
| Tables | **TanStack Table** | dense virtualized grids |
| Forms | **react-hook-form + zod** | mapping wizards, rule editors |

---

## 4. Information architecture

Two surfaces, one design language.

### 4.1 Public site (`/`, marketing)

```
/                landing — hero WebGL + story sections
/product         engine deep-dive (stages animated)
/docs*           link out to API docs (Swagger) + rendered markdown docs
/demo            self-serve demo — runs the sample-data pipeline live
/login           auth (split-screen, brand left / form right)
```

* `/demo` is the differentiator: it plays the `demo.py` flow through the
  real API and renders the run results with the match visualizer —
  a portfolio reviewer sees the engine work without installing anything.

### 4.2 Portal (`/app/*`, authenticated)

```
/app                     dashboard (ops overview)
/app/providers           providers + rule versions
/app/providers/:id       detail: config, version timeline, edit rules
/app/imports             import list (both types, filters)
/app/imports/new         upload wizard
/app/imports/:id         detail: status, row errors, file info
/app/runs                run list
/app/runs/:id            run detail — the match explorer
/app/exceptions          triage queue
/app/exceptions/:id      triage workspace (deep-linkable)
/app/periods             period list
/app/periods/:id         detail + governed close
/app/reports             overview / reconciliation / exceptions /
                         settlements (tabbed)
/app/team                users + roles
/app/audit               audit log
/app/settings            org settings, theme, session
```

Shell: left sidebar (collapsible to icons), top bar with org switcher,
command palette (`⌘K`) — jump to run/exception/txn by ref. Search
params carry all filter state — every view is a shareable URL.

---

## 5. Page-by-page

### 5.1 Landing `/`

Sections, scroll-linked via ScrollTrigger:

1. **Hero** — full-viewport WebGL: two particle streams (cyan left,
   violet right, ~2–4k points in a custom shader flow-field) drift
   inward, pair off, ignite green. Over it: headline
   *"Every transaction accounted for."* + sub + two CTAs
   (*Run the demo*, *Read the docs*). Particles respond subtly to
   cursor. FPS-gated: drops to a static CSS version under ~30fps or
   reduced-motion.
2. **Ticker strip** — mono-font stats ticking live (records processed,
   match rate) — can hit the demo API or replay canned numbers.
3. **How it works** — 3 cards (Import → Reconcile → Resolve) that
   assemble on scroll; a mini diagram where two columns of pills snap
   together into matched pairs.
4. **The engine, staged** — vertical timeline of the 7 stages
   (duplicates → reference → alias → 1:N → N:1 → fallback →
   classification); each stage expands with an example + its outcomes
   as you scroll past.
5. **Explainability** — a rendered evidence card (real `checks[]` JSON,
   syntax-tinted) — "every decision carries its proof."
6. **Reliability** — idempotency/job-claim/dedupe as small cards; copy
   lifted from `docs/reliability.md`.
7. **API band** — mono code block with a real curl + JSON response.
8. **CTA + footer**.

### 5.2 `/demo`

Guided 4-step overlay over a live visualization:
*provision org → upload files → run → results*. Each step animates the
match graph filling in; ends on the full match explorer. Fallback:
pre-recorded canned data if API unreachable (clearly labeled).

### 5.3 Login `/login`

Split screen: left = brand panel (WebGL or static convergence art +
product line), right = clean form (email/password, show/hide, error
shake). Refresh cookie flow is invisible; on success, settle-transition
into `/app`.

### 5.4 Dashboard `/app`

- KPI row: records today, match rate (animated % ring), open exceptions
  (count by severity), runs this period — numbers tick up on load.
- Match-rate area chart (7/30 days), outcome donut, settlement-state bars.
- "Needs attention" rail: highest-severity open exceptions, failed
  imports, pending runs — deep links.
- Recent runs list. All from `/reports/overview` + list endpoints.

### 5.5 Providers

- List: provider cards — code, version count, active version chip,
  records in last run.
- Detail: tabbed — **Mapping** (visual column mapper: canonical field ↔
  CSV column, two-column drag pairing), **Rules** (alias rules as
  editable transform chips w/ live preview — type a ref, see it
  normalize), **Fees** (fee config editor w/ a calculator preview —
  enter gross, see fee + net live), **Versions** (timeline of rule
  versions, effective windows, "active" marker).

### 5.6 Imports

- List: table — ref (`IMP-000041`), type badge, filename, rows
  ok/dup/error, status pill, uploaded by/at. Filter by type/status/date.
- **Upload wizard** (3 steps):
  1. Drag-drop zone (border animates a convergence sweep on hover);
     type = internal | provider (+ provider picker).
  2. Parse preview — first ~20 rows rendered as a table with
     normalization applied (mono refs, right-aligned minor-unit money);
     validation errors inline before commit.
  3. Progress — job status streams in; completes into a
     "N accepted, M duplicates, K row errors" card → CTA to detail.
- Detail: header stats, status timeline, **row-error table** (row #,
  field, message, raw value) — the file-forensics view.

### 5.7 Runs — list

Table: ref, provider, records in/out, match-rate bar, exceptions count,
status, created. Filters: status/date/provider. Row hover raises.
Click → detail.

### 5.8 Run detail `/app/runs/:id` — **the signature screen**

Three zones:

1. **Header** — run ref, status pill, versions pinned (engine/rules/fee
   chips), stats (matched/total, match-rate ring, exception count),
   actions (rerun — mints new run, confirms in modal).
2. **Match explorer** (the visualizer, top 60% of attention):
   - Two lanes: internal records left, provider records right.
   - **Edges** drawn as bezier curves, colored by outcome
     (green solid = match families, amber dashed = potential,
     red = mismatch evidence link).
   - 1:N / N:1 groups render as fanned edges with a shared node.
   - Hover edge → evidence tooltip; click → evidence drawer slides in
     right showing the `checks[]` table (field, expected, observed,
     pass/fail) — expected values tinted `internal`, observed
     `provider`, failures flagged.
   - Zoom/pan (canvas or WebGL for >500 edges; SVG+GSAP below that).
   - Toggle chips: hide exact matches (the noise) to surface only
     interesting outcomes — the "aha" control.
   - Leftovers render dimmed at lane bottoms (unmatched → exceptions).
3. **Tabs beneath**: Matches (dense table: type, refs, outcome badge,
   amount, evidence → drawer), Exceptions (scoped list → triage),
   Settlement entries (legs per txn), Raw JSON (collapsible).

This screen is the portfolio centerpiece — it's the "oh wow" moment.
Budget real effort here.

### 5.9 Exceptions — queue + triage workspace

- **Queue**: split into severity lanes or filterable table — ref, type
  badge, txn ref, severity dot, status, assignee, age. Saved filters.
  Sort defaults: severity desc, age desc.
- **Workspace** (`/exceptions/:id` or in-place right panel): the
  productivity screen —

  ```
  [record card: internal txn]  ⇄  [record card: provider record]
  [evidence table — the checks[] that produced the exception]
  [timeline: status events + notes, append-only, seq-ordered]
  [action bar: Investigate / Accept / Escalate / Resolve
             + note editor + assignee picker]
  ```

  Keyboard-first: `j/k` move queue, `x` select, `1-4` actions, `n` note.
  Status transitions animate the state pill (morph, don't swap).
  Resolve modal: category select + explanation; explains the
  governed-close rule inline.

### 5.10 Periods

- List: period cards — name, window, status pill, run count, open
  exception chip.
- Detail: run membership table, close checklist (all runs terminal ✓,
  N outstanding exceptions → "accept with reason" field), governed
  **close modal** — summary preview → seal animation (the period card
  visibly locks: border draws, status stamps) → frozen `close_summary`
  rendered as a certificate-like card. Reopen guarded by role + reason.

### 5.11 Reports

Tabbed (`/reports/overview|reconciliation|exceptions|settlements`):
KPI cards + 1–2 charts each, consistent token colors, CSV/JSON export
buttons (download from the same endpoints). Charts animate bars/lines
on mount; tables sortable.

### 5.12 Team, Audit, Settings

- Team: user table + role select, invite/deactivate.
- Audit: append-only event table (actor, action, target, at) — mono
  timestamps, filter by action/entity.
- Settings: org name, theme toggle (dark/light/system), session info,
  danger zone.

---

## 6. Flows

### 6.1 Onboarding (first-run)

```
provision org + admin → login → empty dashboard w/ guided checklist:
  ① create provider → ② configure version (mapper + aliases + fees)
  ③ upload files → ④ run → ⑤ explore results
```
Checklist persists until first completed run; each step deep-links to
the right wizard. `/demo` doubles as the teach-me path.

### 6.2 Daily loop

```
upload imports → create run → dashboard updates →
open match explorer → triage exceptions (queue → workspace → resolve)
→ period close when clean
```

### 6.3 Error/recovery flows

- Run failed → retry button (409-aware), error banner with `last_error`.
- Import with row errors → detail → fix file → re-upload (dedupe
  explains itself if identical bytes).
- Stale exception: assignment + escalation path visible in timeline.

---

## 7. Motion & interaction spec

| Moment | Spec |
|---|---|
| Page enter | `opacity 0 → 1` + `translateY 8px`, 280ms ease-settle; siblings stagger 50ms |
| Card → detail | shared-element morph (FLIP) via Motion `layoutId` |
| Number tickers | odometer roll to value on enter, 600ms |
| Match edge draw | SVG stroke-dashoffset, 400ms, staggered by outcome |
| Status pill | morph width + color cross-fade; never layout-thrash |
| Drawer | slide + 1px border reveal, 280ms; ESC/scrim close |
| Hover on cards | `translateY(-2px)` + `surface-2 → surface-3`, 150ms |
| Buttons | press `scale(0.97)`; primary gets a 1px green inner glow |
| Skeletons | shimmer sweep `120deg` gradient, 1.2s — never spinners for data |
| Hero WebGL | continuous flow-field; pointer parallax ±8px; scroll fades to `bg-0` |
| 404/empty | mini convergence illustration + one-line explainer + CTA |

Reduced motion: swap all of the above to instant/opacity-only;
WebGL → static poster image.

---

## 8. Component inventory (portal)

Primitives (restyled shadcn): Button, Input, Select, Dialog, Drawer,
Tabs, Tooltip, Popover, DropdownMenu, Badge, Card, Table, Skeleton,
Toast, Command palette.

Domain components:

- `MoneyValue` — mono, right-aligned, `+"₦"`-style currency prefix,
  colored by sign/context
- `RefChip` — `RUN-000041`-style mono chip, copy-on-click
- `OutcomeBadge` / `StatusPill` / `SeverityDot` — token colors only
- `EvidenceTable` — renders `checks[]` (field / expected / observed / ✓✗)
- `RecordCard` — mini card for one transaction (ref, amount, date, side-tinted)
- `MatchExplorer` — the lanes+edges canvas + evidence drawer
- `ExceptionTimeline` — seq-ordered events + notes
- `ColumnMapper` — two-column drag pairing for provider mappings
- `FeePreview` — live fee calculator bound to the config form
- `KpiCard`, `RateRing`, `TrendChart`, `QueueTable`
- `EmptyState` — illustration + explainer + CTA (per-section variants)

---

## 9. API surface map

| Screen | Endpoints |
|---|---|
| Login | `POST /auth/login`, `POST /auth/refresh` (cookie) |
| Dashboard | `GET /reports/overview`, `GET /reconciliation-runs`, `GET /exceptions` |
| Providers | `/providers*`, `/providers/{id}/versions*` |
| Imports | `POST /imports/{type}`, `GET /imports*`, `GET /imports/{id}` + row errors |
| Runs | `POST /reconciliation-runs`, `GET /runs*`, `/summary`, `/matches`, `/exceptions`, `/rerun` |
| Exceptions | `/exceptions*`, `/{id}/transition|notes|resolve|assign|events` |
| Periods | `/periods*`, `/{id}/close|reopen|events` |
| Reports | `/reports/*` |
| Team/Audit | `/users*`, `/audit*` |
| Docs | Swagger at `/docs` (link out) |

Auth: access token in memory (not localStorage), refresh cookie rotates;
401 → silent refresh → retry once → login.

---

## 10. Quality bar

- **Perf**: FCP < 1.2s marketing (poster first, WebGL async), portal
  route-chunked; match explorer targets 60fps at 500 edges (canvas) /
  WebGL beyond; every list ≥ 1k rows virtualized.
- **a11y**: full keyboard nav incl. exception triage; focus-visible
  rings (`border-strong`); semantic colors never sole signal (icons +
  labels too); contrast AA minimum.
- **States**: every screen spec'd for loading (skeleton), empty
  (illustrated + guided), error (retry w/ message). No blank walls.
- **Browser**: evergreen; test dark AND light on each screen.

---

## 11. Build order

1. **M1 — Foundation**: Vite+TS scaffold, tokens (CSS vars), Tailwind,
   fonts, Motion, TanStack Query/Router, API client + auth flow,
   app shell (sidebar/topbar/command palette).
2. **M2 — Core screens**: Dashboard, imports list+upload, runs list,
   run detail (tables first, explorer stubbed).
3. **M3 — The explorer**: lanes + edges + evidence drawer. Biggest
   single deliverable.
4. **M4 — Exception workspace** + periods + reports + team/audit.
5. **M5 — Public site**: landing w/ WebGL hero, product, demo, login
   polish.
6. **M6 — Polish pass**: motion spec applied end-to-end, a11y audit,
   perf budget check, dark+light verification.

Milestone gate: each M ships working against the real API — the
`sample-data` fixture + `demo.py` flow is the standing demo dataset.
