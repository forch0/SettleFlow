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
      gsap.utils.toArray<HTMLElement>('.stage-row').forEach((el, i) => {
        gsap.from(el, {
          opacity: 0,
          x: i % 2 ? 40 : -40,
          duration: 0.6,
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
          <span className="brand-gradient inline-block size-6 rounded-md" />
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

      {/* how it works */}
      <section className="mx-auto max-w-5xl px-6 py-28">
        <h2 className="reveal text-center text-3xl font-semibold tracking-tight">
          Import → Reconcile → Resolve
        </h2>
        <p className="reveal mx-auto mt-3 max-w-xl text-center text-text-2">
          Three moves. No spreadsheets, no mystery, no silent drops.
        </p>
        <div className="mt-12 grid grid-cols-1 gap-4 md:grid-cols-3">
          {[
            ['01', 'Import', 'Stream CSV/XLSX through validation and dedupe into canonical transactions — one atomic commit per file.'],
            ['02', 'Reconcile', 'A pure, deterministic engine matches records through seven explainable stages.'],
            ['03', 'Resolve', 'Divergences become typed exceptions with lifecycle, notes, and governed resolution.'],
          ].map(([n, t, d]) => (
            <div key={n} className="reveal rounded-[10px] border border-border bg-surface-1 p-6">
              <p className="font-mono text-xs text-matched">{n}</p>
              <h3 className="mt-2 font-semibold">{t}</h3>
              <p className="mt-2 text-[13px] leading-relaxed text-text-2">{d}</p>
            </div>
          ))}
        </div>
      </section>

      {/* engine stages */}
      <section className="border-y border-border bg-bg-1 py-28">
        <div className="mx-auto max-w-3xl px-6">
          <h2 className="reveal text-center text-3xl font-semibold tracking-tight">
            The engine, in stages
          </h2>
          <p className="reveal mx-auto mt-3 max-w-lg text-center text-text-2">
            Cheapest certainty first, human judgment last — every stage explains
            itself.
          </p>
          <div className="mt-12 space-y-3">
            {STAGES.map(([n, t, d]) => (
              <div
                key={n}
                className="stage-row flex gap-5 rounded-[10px] border border-border bg-surface-1 p-5"
              >
                <span className="font-mono text-sm text-matched">{n}</span>
                <div>
                  <h3 className="text-sm font-semibold">{t}</h3>
                  <p className="mt-1 text-[13px] text-text-2">{d}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* explainability */}
      <section className="mx-auto max-w-5xl px-6 py-28">
        <div className="grid items-center gap-10 md:grid-cols-2">
          <div className="reveal">
            <h2 className="text-3xl font-semibold tracking-tight">
              Every match ships its proof
            </h2>
            <p className="mt-4 text-text-2">
              The engine never just says "matched" — it persists a structured
              evidence table: which rule fired, which fields were checked,
              expected vs observed, stage by stage. Audit without reading
              source code.
            </p>
          </div>
          <div className="reveal rounded-[10px] border border-border bg-surface-1 p-5 font-mono text-xs">
            <p className="text-text-3">// match evidence</p>
            <pre className="mt-3 space-y-1.5">
              <div className="flex justify-between"><span className="text-text-2">rule</span><span className="text-matched">FEE_RULE:v3</span></div>
              <div className="flex justify-between"><span className="text-text-2">reference</span><span>TXN-FEE-001</span></div>
              <div className="flex justify-between"><span className="text-internal">expected net</span><span className="font-mono">2,495,000</span></div>
              <div className="flex justify-between"><span className="text-provider">observed</span><span className="font-mono">2,495,000</span></div>
              <div className="flex justify-between"><span className="text-text-2">fee explained</span><span className="text-matched">✓ ₦50 flat</span></div>
              <div className="flex justify-between"><span className="text-text-2">outcome</span><span className="text-matched">fee_adjusted_match</span></div>
            </pre>
          </div>
        </div>
      </section>

      {/* reliability grid */}
      <section className="mx-auto max-w-5xl px-6 pb-28">
        <h2 className="reveal text-center text-3xl font-semibold tracking-tight">
          Built for the days things go wrong
        </h2>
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

      {/* CTA */}
      <section className="grain convergence-wash border-t border-border py-24 text-center">
        <h2 className="reveal text-3xl font-semibold tracking-tight">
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
