import { cn } from '../../lib/cn'
import type { ReactNode } from 'react'

export function DataTable({
  headers,
  children,
}: {
  headers: ReactNode[]
  children: ReactNode
}) {
  return (
    <div className="overflow-x-auto rounded-[10px] border border-border bg-surface-1">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-border text-[11px] uppercase tracking-wider text-text-3">
            {headers.map((h, i) => (
              <th key={i} className="px-4 py-3 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="[&>tr]:border-b [&>tr]:border-border [&>tr:last-child]:border-0 [&>tr]:transition-colors [&>tr:hover]:bg-surface-2">
          {children}
        </tbody>
      </table>
    </div>
  )
}

export function Td({
  className,
  children,
  onClick,
}: {
  className?: string
  children?: ReactNode
  onClick?: () => void
}) {
  return (
    <td className={cn('px-4 py-2.5', className)} onClick={onClick}>
      {children}
    </td>
  )
}

export function Tr({
  className,
  children,
  onClick,
}: {
  className?: string
  children: ReactNode
  onClick?: () => void
}) {
  return (
    <tr
      className={cn(onClick && 'cursor-pointer', className)}
      onClick={onClick}
    >
      {children}
    </tr>
  )
}
