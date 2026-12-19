import { cn } from '../../lib/cn'
import type { InputHTMLAttributes, SelectHTMLAttributes } from 'react'

const base =
  'w-full rounded-md border border-border bg-surface-2 px-3 text-sm ' +
  'text-text-1 placeholder:text-text-3 outline-none transition-colors ' +
  'duration-150 focus:border-border-strong disabled:opacity-50'

export function Input({
  className,
  ...rest
}: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(base, 'h-9', className)} {...rest} />
}

export function Select({
  className,
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn(base, 'h-9', className)} {...rest}>
      {children}
    </select>
  )
}

export function Label({
  className,
  children,
}: {
  className?: string
  children: React.ReactNode
}) {
  return (
    <label
      className={cn('mb-1.5 block text-[13px] font-medium text-text-2', className)}
    >
      {children}
    </label>
  )
}
