import { cn } from '../../lib/cn'
import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('skeleton rounded-md', className)} />
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string
  body?: string
  action?: ReactNode
}) {
  return (
    <div className="convergence-wash relative flex flex-col items-center justify-center rounded-[10px] border border-dashed border-border-strong px-6 py-14 text-center">
      <div className="mb-3 flex items-center gap-2 opacity-70">
        <span className="h-1.5 w-8 rounded-full bg-internal" />
        <span className="text-text-3">⟷</span>
        <span className="h-1.5 w-8 rounded-full bg-provider" />
      </div>
      <p className="text-sm font-medium text-text-1">{title}</p>
      {body && <p className="mt-1 max-w-sm text-[13px] text-text-2">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: string
  actions?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-text-1">
          {title}
        </h1>
        {description && (
          <p className="mt-0.5 text-[13px] text-text-2">{description}</p>
        )}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Drawer({
  open,
  onClose,
  title,
  children,
  width = 440,
}: {
  open: boolean
  onClose: () => void
  title?: ReactNode
  children: ReactNode
  width?: number
}) {
  const [mounted, setMounted] = useState(open)
  useEffect(() => {
    if (open) setMounted(true)
  }, [open])
  if (!mounted) return null
  return createPortal(
    <div
      className={cn(
        'fixed inset-0 z-50 transition-colors duration-200',
        open ? 'bg-black/40' : 'bg-black/0 pointer-events-none',
      )}
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width,
          transitionTimingFunction: 'var(--ease-settle)',
        }}
        className={cn(
          'absolute right-0 top-0 h-full overflow-y-auto border-l ' +
            'border-border bg-surface-1 shadow-[0_24px_64px_rgba(0,0,0,.5)] ' +
            'transition-transform duration-300',
          open ? 'translate-x-0' : 'translate-x-full',
        )}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-border bg-surface-1/90 px-5 py-4 backdrop-blur">
          <div className="min-w-0 flex-1">{title}</div>
          <button
            onClick={onClose}
            className="rounded-md p-1.5 text-text-3 hover:bg-surface-3 hover:text-text-1 transition-colors"
          >
            <X size={16} />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>,
    document.body,
  )
}

export function Modal({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  children: ReactNode
}) {
  if (!open) return null
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-[14px] border border-border bg-surface-1 p-6 shadow-[0_24px_64px_rgba(0,0,0,.5)]"
      >
        <h2 className="mb-4 text-base font-semibold text-text-1">{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  )
}
