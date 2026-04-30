/**
 * components/layout/Footer.tsx
 * Responsive ARIA footer.
 */

'use client'

import { Globe } from 'lucide-react'
import { COPY }  from '@/app/constants'

export function Footer() {
  return (
    <footer className="
      flex items-center justify-center gap-2
      px-4 py-3 sm:py-4
      border-t border-white/5
      flex-shrink-0
    ">
      <Globe className="w-3 h-3 text-white/20 flex-shrink-0" />
      <span className="text-[10px] sm:text-xs text-white/20 text-center">
        {COPY.FOOTER}
      </span>
    </footer>
  )
}