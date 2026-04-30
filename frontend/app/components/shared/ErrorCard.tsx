/**
 * components/shared/ErrorCard.tsx
 * Error display with retry action.
 */

'use client'

import { motion }   from 'framer-motion'
import { AlertCircle } from 'lucide-react'
import { VARIANTS } from '@/app/constants'

interface ErrorCardProps {
  message: string
  onRetry: () => void
}

export function ErrorCard({ message, onRetry }: ErrorCardProps) {
  return (
    <motion.div
      key="error"
      {...VARIANTS.fadeIn}
      className="flex flex-col items-center gap-4 sm:gap-6 w-full max-w-md mx-auto py-8"
    >
      <div className="
        w-12 h-12 sm:w-14 sm:h-14 rounded-full
        bg-red-500/10 border border-red-500/20
        flex items-center justify-center
      ">
        <AlertCircle className="w-5 h-5 sm:w-6 sm:h-6 text-red-400" />
      </div>

      <div className="
        bg-red-500/8 border border-red-500/15
        rounded-2xl px-4 sm:px-6 py-4 sm:py-5
        text-center w-full
      ">
        <p className="text-red-400 font-medium text-sm sm:text-base">
          Something went wrong
        </p>
        <p className="text-white/40 text-xs sm:text-sm mt-1 sm:mt-2 leading-relaxed">
          {message}
        </p>
      </div>

      <button
        onClick={onRetry}
        className="
          text-xs sm:text-sm text-white/40 hover:text-orange-400
          transition-colors px-4 py-2 rounded-lg
          border border-white/10 hover:border-orange-500/30
          hover:bg-orange-500/5
        "
      >
        Try again
      </button>
    </motion.div>
  )
}