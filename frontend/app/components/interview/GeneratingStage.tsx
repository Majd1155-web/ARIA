/**
 * components/interview/GeneratingStage.tsx
 * Generation in progress — spinner + app name.
 */

'use client'

import { motion } from 'framer-motion'
import { Sparkles } from 'lucide-react'
import { COPY, VARIANTS } from '@/app/constants'
import type { AppSpec } from '@/app/types'

interface GeneratingStageProps {
  spec: AppSpec | null
}

export function GeneratingStage({ spec }: GeneratingStageProps) {
  return (
    <motion.div
      key="generating"
      {...VARIANTS.fadeIn}
      className="flex flex-col items-center gap-6 sm:gap-8 py-4 sm:py-8 w-full"
    >
      {/* spinner */}
      <div className="relative">
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 3, repeat: Infinity, ease: 'linear' }}
        >
          <Sparkles className="w-10 h-10 sm:w-12 sm:h-12 text-orange-400" />
        </motion.div>
        <div className="
          absolute inset-0 blur-2xl opacity-40
          bg-orange-500 scale-150
          animate-pulse
        " />
      </div>

      {/* message */}
      <div className="text-center px-4">
        <p className="text-white/80 text-base sm:text-lg lg:text-xl font-light">
          {COPY.GENERATING}
        </p>
        <p className="text-white/30 text-xs sm:text-sm mt-1 sm:mt-2">
          {COPY.GENERATING_SUB}
        </p>
      </div>

      {/* progress dots */}
      <div className="flex gap-1.5">
        {[0, 1, 2].map((i) => (
          <motion.div
            key={i}
            className="w-1.5 h-1.5 rounded-full bg-orange-500/60"
            animate={{ opacity: [0.3, 1, 0.3], scale: [0.8, 1.2, 0.8] }}
            transition={{ duration: 1.2, repeat: Infinity, delay: i * 0.2 }}
          />
        ))}
      </div>

      {/* app card */}
      {spec && (
        <motion.div
          initial={{ opacity: 0, y: 12, scale: 0.96 }}
          animate={{ opacity: 1, y: 0,  scale: 1 }}
          className="
            bg-gradient-to-b from-white/6 to-white/2
            border border-white/10 rounded-2xl
            px-5 sm:px-6 py-4 text-center
            w-full max-w-xs sm:max-w-sm
            shadow-[0_8px_32px_#00000040]
          "
        >
          <p className="text-orange-400 font-semibold text-base sm:text-lg">
            {spec.app_name}
          </p>
          <p className="text-white/40 text-xs sm:text-sm mt-1 leading-relaxed">
            {spec.description}
          </p>
        </motion.div>
      )}
    </motion.div>
  )
}