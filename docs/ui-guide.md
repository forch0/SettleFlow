# SettleFlow UI Guide — reusable design system

How this product's UI is designed, tokenized, and composed — written so
another project can lift the system wholesale (landing page + ops portal).

Source of truth: `frontend/src/styles.css` (tokens), `frontend/src/components/`
(primitives), `frontend/src/routes/Landing.tsx` (section recipes).

---

## 1. The design idea: color and motion *are* the product

One creative concept drives everything — **convergence**: two sides meet and
settle into agreement. Every visual decision encodes it:

- Two domain colors (cyan / violet) always represent "the two sides of the data"
- A resolution color (mint) always means "agreement reached"
- Problems always move amber → red — never arbitrary
- The signature animation is a *settle*: fast glide + soft snap, two things
  coming together

**For another project**: find your one metaphor (convergence, flow, ledger,
signal…) and let it dictate the palette + easing. A product whose visual
language explains itself reads as designed, not decorated.

---

## 2. Design tokens

All colors are CSS custom properties — components never use raw hex. Tokens
are bridged into Tailwind v4 via `@theme inline` (`--color-*` → `bg-*`,
`text-*`, `border-*` utilities).

### Semantic domain colors

| Token | Dark | Light | Meaning |
|---|---|---|---|
| `--internal` | `#4CC9F0` | `#0891B2` | side A of the data (cyan) |
| `--provider` | `#9D8DF1` | `#6D5FD3` | side B (violet) |
| `--matched` | `#3DDC97` | `#0DA271` | agreement / success (mint) |
| `--warn` | `#FBBF24` | `#D97706` | needs attention |
| `--danger` | `#F97066` | `#DC2626` | problem / destructive |
| `--accent` / `--accent-2` | matched / internal | same | brand accents |

### Surfaces, text, borders

| Token | Dark | Light | Usage |
|---|---|---|---|
| `--bg-0` | `#06090F` | `#F2F5F9` | page background |
| `--bg-1` | `#0B1119` | `#FAFBFD` | banded section background |
| `--surface-1` | `#101927` | `#FFFFFF` | cards |
| `--surface-2` | `#16202F` | `#F6F8FB` | inputs, wells, hover |
| `--surface-3` | `#1D2A3E` | `#EDF1F7` | active states |
| `--border` | `#1E2B3F` | `#DDE4EE` | hairlines |
| `--border-strong` | `#2B3B54` | `#BFCCE0` | emphasis borders, focus |
| `--text-1` | `#E8EEF7` | `#0B1119` | primary |
| `--text-2` | `#94A6BE` | `#45546B` | secondary |
| `--text-3` | `#70809A` | `#7D8CA3` | tertiary/meta (keep ≥ 4.5:1) |

### Typography

- **Inter Tight Variable** — UI/heading sans (tight tracking on headings)
- **JetBrains Mono Variable** — *all* money, references, IDs, metrics, code —
  always with `tabular-nums` so columns of digits align
- Scale: `xs`(12) / `sm`(13.5) / base(15) / `lg`(17) / `xl`(20) / `2xl`(24) /
  `3xl`(30) / `5xl`(48) / `6xl`(60); headings `font-semibold tracking-tight`
- Rule: **numbers are hero content** in a financial product — metrics are set
  large in mono, never buried in prose

### Geometry

- Radius: `6px` controls · `10px` cards/containers · `999px` pills
- Spacing: 4px grid; sections `py-28` (112px); page gutters `px-6`
- Borders: hairline `1px var(--border)` — depth comes from hairlines +
  surface steps, **not shadows** (shadows only on drawers/modals/large
  "terminal" cards)

---

## 3. Signature CSS utilities

```css
/* the settle — signature decelerate-snap easing */
:root { --ease-settle: cubic-bezier(0.16, 1, 0.3, 1); }

/* grain overlay for hero surfaces — 3.5% opacity noise */
.grain::after { /* feTurbulence data-URI, opacity .035, pointer-events none */ }

/* convergence wash — cyan left, violet right ambient glow */
.convergence-wash {
  background:
    radial-gradient(ellipse 60% 50% at 20% 30%, internal 9%, transparent 70%),
    radial-gradient(ellipse 60% 50% at 80% 60%, provider 9%, transparent 70%);
}

/* brand gradient + headline gradient text */
.brand-gradient { background: linear-gradient(120deg, internal, matched); }
.text-gradient  { same gradient, background-clip: text; }

/* skeleton shimmer — never a spinner */
.skeleton { 3-stop surface-2→surface-3 gradient, 200% bg-size, 1.2s slide; }
```

### Theming

`[data-theme='dark'|'light']` on `<html>` swaps all tokens; `color-scheme` set
per theme (native scrollbars/inputs follow). Theme choice persisted in
localStorage; `system` resolves via `prefers-color-scheme`. One
`@custom-variant dark` line makes Tailwind `dark:` utilities work with the
attribute.

### Accessibility non-negotiables

- `prefers-reduced-motion` → all animations ~0ms globally **and** the WebGL
  hero renders nothing
- `:focus-visible` → 2px `--border-strong` outline everywhere
- Canvases/decorative SVGs are `aria-hidden`; color is never the only signal
  (statuses always have text labels)
- Hero text gets a **contrast scrim** — radial `bg-0` fading out — so type
  stays readable over any animation behind it

---

## 4. Landing page recipe — the section grammar

The anti-pattern to avoid ("AI slop"): every section being the same
`border + bg card` grid with gray paragraphs and tiny chips. Instead:

**Every section gets a numbered eyebrow** — `01 / the loop`, `02 / capabilities` —
a consistent header pattern (`SectionHead`) that makes the page read as
chapters, not a blur. Then give **each section its own visual idiom**:

| # | Section | Idiom | Why it works |
|---|---|---|---|
| hero | headline + CTAs | WebGL particle field (two streams converging) + contrast scrim + gradient text | the product metaphor as the first thing you see |
| 01 | job flow | **Stepper** — numbered nodes on a gradient connector line | sequence reads as a path, not cards |
| 02 | capabilities | **Bento** — asymmetric grid (4+2 / 2×3 / 3+3 spans) on a banded bg | uneven spans create editorial hierarchy |
| 03 | engine stages | **Vertical rail timeline** — numbered dots on a gradient line, left rail | ordered list that *looks* ordered |
| 04 | proof | **Terminal card** — traffic-light dots, dark pane, mono evidence table | "show the artifact" instead of describing it |
| 05 | reliability | icon grid (the one place cards are fine) | quick-scan feature list |
| 06 | use cases | **Metric-led dossiers** — case no + biz name → huge mono metric → one-liner; featured case with a real diagram | numbers anchor, copy supports |
| 07 | CTA | gradient wash band | bookends the hero |

**Background rhythm**: plain → band(`bg-1`) → plain → band — alternating
backgrounds are the section separators; no dividers needed.

**Story order**: hero → the loop (what it does end-to-end) → capabilities
(what it has) → engine (how it works) → proof (why believe it) →
reliability (why trust it) → use cases (who it's for) → CTA.

### Rules that keep it from looking generated

- **One lead element per section** — a featured card, a diagram, a terminal,
  big numbers. Never N identical units.
- **Metrics are the visual anchor** — `font-mono text-4xl tabular-nums` in a
  semantic color; copy is one line underneath.
- **Kill chip salads** — more than ~4 small pills in a card reads as filler.
  Use hairline-separated stat pairs instead.
- **Body copy cap** — if a card needs >3 lines of `text-2` prose, the concept
  isn't visual enough yet.
- Vary card chrome: accent left-borders, tinted header bands, terminal
  windows, diagrams — but keep radius/spacing/border weight constant.

---

## 5. Portal (app) recipe

- **AppShell**: collapsible sidebar (icon+label nav, active state =
  accent left bar + surface-2 fill) · topbar with breadcrumb-style page
  title, theme toggle, user menu · `bg-0` content area
- **PageHeader**: title + one-line description + right-aligned actions
- **DataTable**: mono headers (10px uppercase tracking), `text-2` cells,
  hairline row borders, `surface-2` row hover; references/money in mono
- **Status language**: `StatusPill`/`OutcomeBadge` — pill with dot,
  semantic colors always paired with a text label
- **Feedback**: skeletons shaped like the content (never spinners),
  `EmptyState` (icon + title + one-line body + action), `Drawer` for
  detail/evidence, `Modal` for mutations
- **Explorer pattern** (the flagship screen): two lanes + edges — left lane
  nodes (internal cyan), right lane nodes (provider violet), bezier edges
  colored by outcome, click → evidence drawer
- **Keyboard-first triage**: `j/k` move, `x` select/action, `1–4` status
  shortcuts, `n` notes — ops queues should be drivable without a mouse
- **Auth UX**: in-memory access token + rotating refresh cookie; silent
  refresh on 401 inside the API client — the user never sees a session
  flicker

---

## 6. Motion spec

| Moment | Animation |
|---|---|
| Section entrance | `opacity 0 + y 28 → 0`, 0.7s `power3.out`, staggered, ScrollTrigger `top 85%` |
| Rail/timeline items | `x -24 → 0` slide, 0.55s |
| Hero headline | `y 26` staggered lines, 0.9s |
| Micro-interactions | hover lifts/brightens 150–200ms; press `scale 0.98` |
| Numbers/meters | count-up or width tween, ~0.8s ease-out |
| The "settle" | `cubic-bezier(0.16, 1, 0.3, 1)` — hard deceleration, soft landing |

Stack: GSAP + ScrollTrigger for scroll-driven marketing motion, Motion
for app transitions, `@react-three/fiber` for the WebGL hero
(lazy-loaded, `dpr [1,1.75]`, additive small particles ≤5px,
`powerPreference: high-performance`).

**WebGL hero shader pattern**: two particle streams (`aSide` ±1) travel
toward center; `smoothstep` near-center converges their y and lerps their
color to green — literally "matching" rendered as particles. Fixed small
`gl_PointSize` (2–4.7px) — *never* perspective-scaled sizes (that's what
caused the white-wall bug).

---

## 7. Anti-patterns (the "AI slop" checklist)

- ✗ N identical cards per section → vary spans, feature one, diagram one
- ✗ Long gray paragraphs → numbers/mono as anchors, ≤3 lines of body
- ✗ Stat-chip salads → hairline-separated metric pairs
- ✗ Spinners → content-shaped skeletons
- ✗ Equal-weight everything → one hero element per section
- ✗ Random accent colors → semantic palette only
- ✗ Rounded-everything → 6px/10px/999px discipline
- ✗ Animation without a fallback → reduced-motion + scrim + aria-hidden

---

## 8. Minimal adoption checklist for a new project

1. Copy the token block (`styles.css` `:root` + `[data-theme='light']` +
   `@theme inline` bridge + utilities + reduced-motion + focus rules)
2. Choose your metaphor → rename the two domain colors + resolution color
3. Fonts: `@fontsource-variable/inter-tight` + `jetbrains-mono`
4. Build `SectionHead` + the section idioms you need (stepper, bento,
   rail timeline, terminal card, dossier)
5. Shell primitives: `Button`, `Badge`, `Card`, `Input`, `DataTable`,
   `Feedback` (skeleton/empty/modal/drawer), `StatusPill`
6. Alternate `bg-0`/`bg-1` sections; number the eyebrows
7. Verify: both themes, reduced-motion, keyboard nav, text contrast
