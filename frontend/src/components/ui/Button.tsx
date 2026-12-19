import { cn } from '../../lib/cn'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'primary' | 'ghost' | 'outline' | 'danger'
type Size = 'sm' | 'md'

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  children: ReactNode
}

const variants: Record<Variant, string> = {
  primary:
    'bg-matched text-[#06110c] font-semibold hover:brightness-110 ' +
    'shadow-[inset_0_1px_0_rgba(255,255,255,0.2)] active:scale-[0.97]',
  ghost:
    'text-text-2 hover:text-text-1 hover:bg-surface-3 active:scale-[0.97]',
  outline:
    'border border-border-strong text-text-1 hover:bg-surface-3 active:scale-[0.97]',
  danger:
    'bg-danger/15 text-danger border border-danger/30 hover:bg-danger/25 active:scale-[0.97]',
}

const sizes: Record<Size, string> = {
  sm: 'h-8 px-3 text-[13px] rounded-md',
  md: 'h-9 px-4 text-sm rounded-md',
}

export function Button({
  variant = 'primary',
  size = 'md',
  className,
  children,
  ...rest
}: Props) {
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-2 whitespace-nowrap ' +
          'transition-all duration-150 disabled:opacity-50 disabled:pointer-events-none',
        variants[variant],
        sizes[size],
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  )
}
