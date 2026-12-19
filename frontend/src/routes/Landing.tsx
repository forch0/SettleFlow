import { Suspense, lazy, useEffect, useRef } from 'react'
import { Link } from '@tanstack/react-router'
import { gsap } from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { Button } from '../components/ui/Button'
import { ArrowRight, FileUp, GitCompareArrows, ShieldCheck, Lock, History, Repeat } from 'lucide-react'

gsap.registerPlugin(ScrollTrigger)

const Hero = lazy(() =>
  import('../components/webgl/ConvergenceField').then((m) => ({
    default: m.ConvergenceField,
  })),
)

const STEPS = [
  ['Configure', 'Mapping, aliases & fee rules — versioned per provider'],
  ['Import', 'CSV/XLSX → validated, deduped, canonical transactions'],
  ['Reconcile', 'Deterministic engine — same inputs, identical outcomes'],
  ['Explain', 'Every match carries expected-vs-observed evidence'],
  ['Triage', 'Exceptions get owners, notes & governed resolutions'],
  ['Close', 'Periods seal with a frozen summary snapshot'],
]

const STAGES = [
  ['1', 'Duplicates', 'In-file repeats are flagged and parked — the first-seen stays matchable.'],
  ['2', 'Reference', 'Normalized references pair records one-to-one.'],
  ['3', 'Alias', 'Provider quirks handled declaratively — strip prefixes, map formats.'],
  ['4', '1:N groups', 'One transaction settled as multiple legs, found by bounded subset-sum.'],
  ['5', 'N:1 groups', 'Bulk settlements covering many transactions at once.'],
  ['6', 'Fallback', 'Same amount + day + currency → nominated as a potential match for humans.'],
  ['7', 'Classification', 'Whatever is left becomes a typed, prioritized exception.'],
]

const RELIABILITY: [React.ComponentType<{ size?: number; className?: string }>, string, string][] = [
  [Lock, 'Idempotent by default', 'File-hash dedupe and idempotency keys mean retries never double-count.'],
  [Repeat, 'Atomic job claiming', 'Runs and imports are claimed with UPDATE…WHERE status — no lost work.'],
  [ShieldCheck, 'Explainable outcomes', 'Every match persists a checks[] evidence table — expected vs observed.'],
  [History, 'Append-only history', 'Exception events, notes and resolutions are sequenced, never mutated.'],
  [FileUp, 'Crash-safe imports', 'Parse + dedupe + job completion commit in one transaction.'],
  [GitCompareArrows, 'Deterministic engine', 'Sorted iteration, injected clock, integer minor units — replayable always.'],
]

const SCENARIOS = [
  {
    caseNo: '02',
    biz: 'MarketLoop · e-commerce marketplace',
    metric: '0.4%',
    metricLabel: 'fee overcharge caught',
    line: '2% + ₦100 is a declared rule — the provider quietly charging 2.4% was flagged on the first run.',
    accent: 'var(--provider)',
  },
  {
    caseNo: '03',
    biz: 'SwiftHaul · COD logistics',
    metric: '₦82k',
    metricLabel: 'divergent remits surfaced',
    line: 'Weekly courier remits vs rider reports — same-reference pairs verified currency → amount → status.',
    accent: 'var(--matched)',
  },
  {
    caseNo: '04',
    biz: 'NorthPay · payment aggregator',
    metric: '3 banks',
    metricLabel: 'closed audit-ready',
    line: 'Quarterly close where every match ships a checks[] evidence table and the period seals with a frozen snapshot.',
    accent: 'var(--warn)',
  },
]

/** Consistent section header — numbered eyebrow makes every section distinct. */
function SectionHead({
  n,
  eyebrow,
  title,
  sub,
}: {
  n: string
  eyebrow: string
  title: string
  sub?: string
}) {
  return (
    <div className="reveal mx-auto max-w-2xl text-center">
      <p className="font-mono text-[11px] uppercase tracking-[0.25em]">
        <span className="text-matched">{n}</span>
        <span className="text-text-3"> / {eyebrow}</span>
      </p>
      <h2 className="mt-3 text-3xl font-semibold tracking-tight">{title}</h2>
      {sub && <p className="mt-3 text-text-2">{sub}</p>}
    </div>
  )
}

export function Landing() {
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const ctx = gsap.context(() => {
      gsap.from('.hero-line', {
        y: 26,
        opacity: 0,
        duration: 0.9,
        ease: 'power3.out',
        stagger: 0.12,
      })
      gsap.utils.toArray<HTMLElement>('.reveal').forEach((el) => {
        gsap.from(el, {
          opacity: 0,
          y: 28,
          duration: 0.7,
          ease: 'power3.out',
          scrollTrigger: { trigger: el, start: 'top 85%' },
        })
      })
      gsap.utils.toArray<HTMLElement>('.rail-item').forEach((el) => {
        gsap.from(el, {
          opacity: 0,
          x: -24,
          duration: 0.55,
          ease: 'power3.out',
          scrollTrigger: { trigger: el, start: 'top 88%' },
        })
      })
    }, root)
    return () => ctx.revert()
  }, [])

  return (
    <div ref={root} className="min-h-screen bg-bg-0 text-text-1">
      {/* nav */}
      <nav className="fixed top-0 z-40 flex w-full items-center justify-between border-b border-border/50 bg-bg-0/70 px-6 py-3 backdrop-blur-md lg:px-10">
        <div className="flex items-center gap-2.5">
          <img src="/favicon.svg" alt="SettleFlow" className="size-6" />
          <span className="font-semibold tracking-tight">SettleFlow</span>
        </div>
        <div className="flex items-center gap-3">
          <a
            href="http://127.0.0.1:8000/docs"
            target="_blank"
            rel="noreferrer"
            className="text-[13px] text-text-2 hover:text-text-1 transition-colors"
          >
            API docs
          </a>
          <Link to="/login">
            <Button size="sm">Sign in <ArrowRight size={13} /></Button>
          </Link>
        </div>
      </nav>

      {/* hero */}
      <section className="grain convergence-wash relative flex min-h-screen items-center justify-center overflow-hidden">
        <Suspense fallback={null}>
          <Hero />
        </Suspense>
        {/* contrast scrim — guarantees readable type over the particle field */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 z-[5]"
          style={{
            background:
              'radial-gradient(ellipse 52% 42% at 50% 50%, var(--bg-0) 15%, color-mix(in oklab, var(--bg-0) 55%, transparent) 55%, transparent 78%)',
          }}
        />
        <div className="relative z-10 px-6 text-center">
          <p className="hero-line mb-4 font-mono text-xs uppercase tracking-[0.3em] text-text-3">
            reconciliation · settlement · control
          </p>
          <h1 className="hero-line mx-auto max-w-3xl text-5xl font-semibold leading-[1.05] tracking-tight sm:text-6xl">
            Every transaction
            <br />
            <span className="text-gradient">accounted for.</span>
          </h1>
          <p className="hero-line mx-auto mt-6 max-w-lg text-text-2">
            A deterministic reconciliation engine: internal records meet
            provider settlements, divergences become typed exceptions, and
            every decision carries its evidence.
          </p>
          <div className="hero-line mt-8 flex justify-center gap-3">
            <Link to="/demo"><Button>Run the live demo</Button></Link>
            <a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">
              <Button variant="outline">API documentation</Button>
            </a>
          </div>
        </div>
        <div className="absolute bottom-6 z-10 font-mono text-[10px] uppercase tracking-[0.3em] text-text-3">
          scroll
        </div>
      </section>

      {/* 01 — the loop: stepper, not cards */}
      <section className="mx-auto max-w-6xl px-6 py-28">
        <SectionHead
          n="01"
          eyebrow="the loop"
          title="From raw files to a sealed period"
          sub="The whole job in one pass — configure, ingest, reconcile, triage, close. Nothing falls through the cracks."
        />
        <div className="relative mt-14">
          <div
            aria-hidden
            className="absolute left-[18px] right-[18px] top-[17px] hidden h-px bg-gradient-to-r from-internal/50 via-border to-matched/50 lg:block"
          />
          <ol className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 lg:grid-cols-6">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="reveal relative">
                <span className="relative z-10 flex size-9 items-center justify-center rounded-full border border-border-strong bg-bg-0 font-mono text-xs text-matched">
                  {i + 1}
                </span>
                <h3 className="mt-4 text-sm font-semibold">{t}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-text-2">{d}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 02 — capabilities: bento on a band */}
      <section className="border-y border-border bg-bg-1 py-28">
        <div className="mx-auto max-w-6xl px-6">
          <SectionHead
            n="02"
            eyebrow="capabilities"
            title="Everything an ops team needs"
            sub="Not a demo — a working system, end to end."
          />
          <div className="mt-12 grid grid-cols-1 gap-4 md:grid-cols-6">
            {/* hero card */}
            <div className="reveal grain convergence-wash relative overflow-hidden rounded-[10px] border border-border bg-surface-1 p-6 md:col-span-4">
              <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
                <div className="flex-1">
                  <h3 className="font-semibold">A matching engine you can trust</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-2">
                    Seven explainable stages — duplicates → reference → alias →
                    1:N → N:1 → fallback → classification. Sorted iteration,
                    injected clock, integer minor units: identical inputs always
                    produce identical outcomes.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {['exact', 'fee-adjusted', 'group', 'potential', 'mismatch'].map(
                      (o) => (
                        <span
                          key={o}
                          className="rounded border border-border-strong bg-surface-2 px-1.5 py-0.5 font-mono text-[10px] text-text-2"
                        >
                          {o}
                        </span>
                      ),
                    )}
                  </div>
                </div>
                {/* mini convergence diagram */}
                <svg viewBox="0 0 160 90" className="w-44 shrink-0" aria-hidden>
                  {[
                    [14, 14, 108, 14],
                    [14, 45, 108, 45],
                    [14, 76, 108, 45],
                  ].map(([x1, y1, x2, y2], i) => (
                    <path
                      key={i}
                      d={`M ${x1} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke="var(--matched)"
                      strokeWidth="1.4"
                      opacity="0.8"
                    />
                  ))}
                  {[14, 45, 76].map((y) => (
                    <circle key={y} cx="14" cy={y} r="3.5" fill="var(--internal)" />
                  ))}
                  {[14, 45].map((y) => (
                    <circle key={y} cx="108" cy={y} r="3.5" fill="var(--provider)" />
                  ))}
                  <circle cx="122" cy="76" r="3.5" fill="var(--warn)" opacity="0.6" />
                </svg>
              </div>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-2">
              <h3 className="text-sm font-semibold">Fee-aware matching</h3>
              <div className="mt-3 space-y-1 font-mono text-xs">
                <p className="text-text-2">gross <span className="float-right">₦25,000.00</span></p>
                <p className="text-text-2">fee <span className="float-right text-warn">−₦50.00</span></p>
                <p className="border-t border-border pt-1 text-text-1">net <span className="float-right text-matched">₦24,950.00</span></p>
              </div>
              <p className="mt-3 text-xs text-text-3">
                Provider fees are declared rules — gaps get explained, not flagged.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-2">
              <h3 className="text-sm font-semibold">Group settlements</h3>
              <div className="mt-3 flex gap-1.5">
                <span className="rounded border border-internal/40 bg-internal/10 px-2 py-0.5 font-mono text-[10px] text-internal">1:N legs</span>
                <span className="rounded border border-provider/40 bg-provider/10 px-2 py-0.5 font-mono text-[10px] text-provider">N:1 bulk</span>
              </div>
              <p className="mt-3 text-xs text-text-3">
                Bounded subset-sum finds settlement legs; oversized groups go to
                humans, not combinatorial search.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-2">
              <h3 className="text-sm font-semibold">Exception lifecycle</h3>
              <div className="mt-3 flex flex-wrap items-center gap-1 font-mono text-[10px] text-text-2">
                <span className="text-warn">open</span>→
                <span className="text-internal">investigating</span>→
                <span className="text-matched">resolved</span>
                <span className="text-text-3">/ accepted / escalated</span>
              </div>
              <p className="mt-3 text-xs text-text-3">
                Assignment, notes, resolutions — every transition in append-only
                history.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-2">
              <h3 className="text-sm font-semibold">Governed period close</h3>
              <p className="mt-3 text-xs leading-relaxed text-text-3">
                A period only seals when runs are terminal and exceptions are
                cleared — or accepted on the record. Reopening needs a reason and
                a role.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-2">
              <h3 className="text-sm font-semibold">Idempotent &amp; replayable</h3>
              <p className="mt-3 text-xs leading-relaxed text-text-3">
                File-hash dedupe, idempotency keys, atomic job claiming — retries
                never double-count. Reruns mint new runs; originals stay frozen.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-3">
              <h3 className="text-sm font-semibold">Multi-tenant by construction</h3>
              <p className="mt-3 text-xs leading-relaxed text-text-3">
                Every query is org-scoped — cross-org reads are 404s, not leaks.
                Four RBAC roles, rotating refresh sessions, deactivated users
                locked out instantly.
              </p>
            </div>

            <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 md:col-span-3">
              <h3 className="text-sm font-semibold">Auditable to the row</h3>
              <p className="mt-3 text-xs leading-relaxed text-text-3">
                Rejected rows kept with codes + original payloads; every mutation
                in the append-only audit log; Prometheus metrics + OpenAPI spec
                for the whole surface.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 03 — engine: vertical rail timeline */}
      <section className="mx-auto max-w-3xl px-6 py-28">
        <SectionHead
          n="03"
          eyebrow="the engine"
          title="Seven stages, cheapest certainty first"
          sub="Each stage either explains a record or passes it down the line — human judgment is the last resort, not the first."
        />
        <div className="relative mx-auto mt-14 max-w-xl">
          <div
            aria-hidden
            className="absolute bottom-3 left-[15px] top-3 w-px bg-gradient-to-b from-internal/60 via-border to-matched/60"
          />
          <ol className="space-y-9">
            {STAGES.map(([n, t, d]) => (
              <li key={n} className="rail-item relative pl-14">
                <span className="absolute left-0 top-0 flex size-8 items-center justify-center rounded-full border border-border-strong bg-bg-0 font-mono text-[11px] text-matched">
                  {n}
                </span>
                <h3 className="text-sm font-semibold">{t}</h3>
                <p className="mt-1 text-[13px] leading-relaxed text-text-2">{d}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 04 — proof: terminal-style evidence card */}
      <section className="border-y border-border bg-bg-1 py-28">
        <div className="mx-auto max-w-5xl px-6">
          <div className="grid items-center gap-10 md:grid-cols-2">
            <div className="reveal">
              <p className="font-mono text-[11px] uppercase tracking-[0.25em]">
                <span className="text-matched">04</span>
                <span className="text-text-3"> / proof</span>
              </p>
              <h2 className="mt-3 text-3xl font-semibold tracking-tight">
                Every match ships its proof
              </h2>
              <p className="mt-4 text-text-2">
                The engine never just says "matched" — it persists a structured
                evidence table: which rule fired, which fields were checked,
                expected vs observed, stage by stage. Audit without reading
                source code.
              </p>
            </div>
            <div className="reveal overflow-hidden rounded-[10px] border border-border bg-[#070a10] font-mono text-xs shadow-[0_20px_60px_-20px_rgba(0,0,0,0.6)]">
              <div className="flex items-center gap-1.5 border-b border-border px-4 py-2.5">
                <span className="size-2.5 rounded-full bg-danger/60" />
                <span className="size-2.5 rounded-full bg-warn/60" />
                <span className="size-2.5 rounded-full bg-matched/60" />
                <span className="ml-3 text-[10px] text-text-3">match · RUN-000001</span>
              </div>
              <pre className="space-y-2.5 p-5">
                <div className="flex justify-between"><span className="text-text-2">rule</span><span className="text-matched">FEE_RULE:v3</span></div>
                <div className="flex justify-between"><span className="text-text-2">reference</span><span>TXN-FEE-001</span></div>
                <div className="flex justify-between"><span className="text-internal">expected net</span><span className="font-mono">2,495,000</span></div>
                <div className="flex justify-between"><span className="text-provider">observed</span><span className="font-mono">2,495,000</span></div>
                <div className="flex justify-between"><span className="text-text-2">fee explained</span><span className="text-matched">✓ ₦50 flat</span></div>
                <div className="mt-2 flex justify-between border-t border-border pt-2.5"><span className="text-text-2">outcome</span><span className="text-matched">fee_adjusted_match</span></div>
              </pre>
            </div>
          </div>
        </div>
      </section>

      {/* 05 — reliability: icon grid */}
      <section className="mx-auto max-w-5xl px-6 py-28">
        <SectionHead
          n="05"
          eyebrow="reliability"
          title="Built for the days things go wrong"
          sub="Retries, crashes, replays — the failure modes are the design."
        />
        <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {RELIABILITY.map(([Icon, t, d]) => (
            <div key={t as string} className="reveal rounded-[10px] border border-border bg-surface-1 p-5">
              <Icon size={18} className="text-matched" />
              <h3 className="mt-3 text-sm font-semibold">{t}</h3>
              <p className="mt-1.5 text-[13px] leading-relaxed text-text-2">{d}</p>
            </div>
          ))}
        </div>
      </section>

      {/* 06 — use cases: persona cards + a real morning */}
      <section className="border-t border-border bg-bg-1 py-28">
        <div className="mx-auto max-w-6xl px-6">
          <SectionHead
            n="06"
            eyebrow="in the wild"
            title="Four businesses, one engine"
            sub="Scenario files — the situations this product was built for."
          />
          <div className="mt-12 space-y-4">
            {/* featured case — Glow & Co salon chain, N:1 */}
            <div className="reveal grain convergence-wash relative overflow-hidden rounded-[10px] border border-border bg-surface-1">
              <div className="grid gap-0 md:grid-cols-5">
                <div className="p-6 md:col-span-3">
                  <p className="font-mono text-[10px] uppercase tracking-widest text-text-3">
                    case 01 · featured
                  </p>
                  <h3 className="mt-1.5 text-lg font-semibold text-internal">
                    Glow &amp; Co — a 12-branch salon chain
                  </h3>
                  <p className="mt-3 max-w-md text-[13px] leading-relaxed text-text-2">
                    Each branch’s POS settles in one daily bulk payment — 12
                    credits against 600+ individual sales. N:1 group matching
                    pairs each credit to its legs by batch + day.
                  </p>
                  <div className="mt-5 flex items-end gap-6">
                    <div>
                      <p className="font-mono text-4xl font-semibold tabular-nums text-warn">
                        3
                      </p>
                      <p className="mt-1 text-xs text-text-3">
                        sales missing from Friday’s batch — exceptions before lunch
                      </p>
                    </div>
                    <div className="border-l border-border pl-6">
                      <p className="font-mono text-4xl font-semibold tabular-nums text-text-1">
                        12<span className="text-text-3">→</span>600+
                      </p>
                      <p className="mt-1 text-xs text-text-3">
                        bulk credits resolved into sales legs
                      </p>
                    </div>
                  </div>
                </div>
                {/* N:1 diagram */}
                <svg
                  viewBox="0 0 220 150"
                  className="h-full min-h-44 w-full md:col-span-2"
                  aria-hidden
                >
                  {[
                    [24, 30], [24, 48], [24, 66], [24, 84], [24, 102],
                  ].map(([x, y], i) => (
                    <g key={i}>
                      <path
                        d={`M 180 75 C 120 75, 70 ${y}, ${x} ${y}`}
                        fill="none"
                        stroke={i === 3 ? 'var(--warn)' : 'var(--matched)'}
                        strokeWidth="1.4"
                        opacity={i === 3 ? 0.9 : 0.55}
                      />
                      <circle
                        cx={x}
                        cy={y}
                        r="4"
                        fill={i === 3 ? 'var(--warn)' : 'var(--internal)'}
                      />
                    </g>
                  ))}
                  <circle cx="180" cy="75" r="9" fill="var(--provider)" />
                  <text
                    x="180"
                    y="130"
                    textAnchor="middle"
                    className="fill-[var(--text-3)]"
                    fontSize="9"
                    fontFamily="var(--font-mono)"
                  >
                    bulk credit
                  </text>
                </svg>
              </div>
            </div>

            {/* compact cases — metric-led dossiers */}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {SCENARIOS.map(({ caseNo, biz, metric, metricLabel, line, accent }) => (
                <div
                  key={caseNo}
                  className="reveal flex flex-col rounded-[10px] border border-border bg-surface-1 p-5"
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-mono text-[10px] uppercase tracking-widest text-text-3">
                      case {caseNo}
                    </span>
                    <span className="truncate font-mono text-[10px] text-text-3">
                      {biz}
                    </span>
                  </div>
                  <p
                    className="mt-5 font-mono text-4xl font-semibold tabular-nums"
                    style={{ color: accent }}
                  >
                    {metric}
                  </p>
                  <p className="mt-1 text-xs text-text-3">{metricLabel}</p>
                  <p className="mt-4 border-t border-border pt-3 text-[13px] leading-relaxed text-text-2">
                    {line}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* a concrete morning */}
          <div className="reveal mt-10 rounded-[10px] border border-border bg-surface-1 p-6">
            <p className="font-mono text-[10px] uppercase tracking-widest text-text-3">
              a real morning
            </p>
            <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-0">
              {[
                ['09:00', 'Provider CSV uploaded — 50 rows parsed, 1 duplicate parked'],
                ['09:02', 'Run completes — 46 matched, 7 typed exceptions'],
                ['09:30', 'Queue triaged — fee gaps explained, 2 accepted, 1 escalated'],
                ['Fri 17:00', 'Period sealed — summary snapshot frozen for audit'],
              ].map(([time, text], i) => (
                <div key={time} className="flex flex-1 items-center gap-3">
                  <div className="min-w-0">
                    <p className="font-mono text-xs text-internal">{time}</p>
                    <p className="mt-1 text-xs leading-relaxed text-text-2">{text}</p>
                  </div>
                  {i < 3 && (
                    <span className="hidden shrink-0 text-text-3 sm:block">→</span>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="grain convergence-wash border-t border-border py-24 text-center">
        <p className="reveal font-mono text-[11px] uppercase tracking-[0.25em] text-text-3">
          07 / run it yourself
        </p>
        <h2 className="reveal mt-3 text-3xl font-semibold tracking-tight">
          See the engine run on real data
        </h2>
        <div className="reveal mt-6 flex justify-center gap-3">
          <Link to="/demo"><Button>Live demo</Button></Link>
          <Link to="/login"><Button variant="outline">Sign in</Button></Link>
        </div>
      </section>

      <footer className="border-t border-border px-6 py-8 text-center font-mono text-xs text-text-3">
        SettleFlow — deterministic reconciliation · built for ops teams
      </footer>
    </div>
  )
}
