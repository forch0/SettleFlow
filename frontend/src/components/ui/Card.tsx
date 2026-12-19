import { cn } from '../../lib/cn'
import type { HTMLAttributes, ReactNode } from 'react'

export function Card({
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      className={cn(
        'rounded-[10px] border border-border bg-surface-1 ' +
          'transition-all duration-150',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
}

export function InteractiveCard({
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div
      className={cn(
        'rounded-[10px] border border-border bg-surface-1 cursor-pointer ' +
          'transition-all duration-150 hover:-translate-y-0.5 hover:bg-surface-2 ' +
          'hover:border-border-strong',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
}
