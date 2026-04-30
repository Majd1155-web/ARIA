/**
 * components/shared/LoadingSpinner.tsx
 * Centered loading spinner with optional message.
 */

'use client'

import { motion } from 'framer-motion'
import { Loader2 } from 'lucide-react'
import { VARIANTS } from '@/app/constants'

interface LoadingSpinnerProps {
  message?: string
}

export function LoadingSpinner({ message }: LoadingSpinnerProps) {
  return (
    <motion.div
      key="loading"
      {...VARIANTS.fadeIn}
      className="flex flex-col items-center gap-4 sm:gap-6 py-8"
    >
      <div className="relative">
        <Loader2 className="w-8 h-8 sm:w-10 sm:h-10 text-orange-400 animate-spin" />
        <div className="
          absolute inset-0 rounded-full
          bg-orange-500/10 blur-xl scale-150
          animate-pulse
        " />
      </div>
      {message && (
        <p className="text-white/40 text-xs sm:text-sm tracking-wide text-center">
          {message}
        </p>
      )}
    </motion.div>
  )
}