/**
 * components/interview/MicButton.tsx
 * Animated microphone button with permission error handling.
 */

'use client'

import { motion }           from 'framer-motion'
import { Mic, MicOff, MicOff as MicDenied } from 'lucide-react'
import type { MicError }    from '@/app/hooks/useMicrophone'

interface MicButtonProps {
  isRecording:   boolean
  size?:         'lg' | 'sm'
  onClick:       () => void
  error?:        MicError | null | undefined
  errorMessage?: string | null | undefined
}

export function MicButton({
  isRecording, size = 'lg', onClick, error, errorMessage
}: MicButtonProps) {
  const outer = size === 'lg'
    ? 'w-20 h-20 sm:w-24 sm:h-24 lg:w-28 lg:h-28'
    : 'w-14 h-14 sm:w-16 sm:h-16'

  const icon = size === 'lg'
    ? 'w-7 h-7 sm:w-8 sm:h-8 lg:w-9 lg:h-9'
    : 'w-5 h-5 sm:w-6 sm:h-6'

  const hasError       = !!error
  const isPermDenied   = error === 'permission_denied'
  const isNotSupported = error === 'not_supported'

  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative flex items-center justify-center">
        {/* recording pulse ring */}
        {isRecording && (
          <motion.div
            className="absolute inset-0 rounded-full bg-red-500/20"
            animate={{ scale: [1, 1.3, 1], opacity: [0.6, 0, 0.6] }}
            transition={{ duration: 1.5, repeat: Infinity, ease: 'easeInOut' }}
          />
        )}

        {/* ambient glow */}
        <div className={`
          absolute inset-0 rounded-full blur-xl opacity-30
          ${hasError
            ? 'bg-red-500'
            : isRecording
              ? 'bg-red-500'
              : 'bg-orange-500'
          }
        `} />

        <motion.button
          onClick={hasError ? undefined : onClick}
          whileHover={!hasError ? { scale: 1.06 } : {}}
          whileTap={!hasError ? { scale: 0.94 } : {}}
          aria-label={
            hasError       ? errorMessage ?? 'Microphone error' :
            isRecording    ? 'Stop recording' :
                             'Start recording'
          }
          disabled={isPermDenied || isNotSupported}
          className={`
            relative ${outer} rounded-full
            flex items-center justify-center
            border transition-all duration-300
            disabled:cursor-not-allowed
            ${hasError
              ? 'bg-red-500/10 border-red-500/30 opacity-70'
              : isRecording
                ? 'bg-red-500/15 border-red-500/50 shadow-[0_0_30px_#ef444430]'
                : 'bg-gradient-to-b from-orange-500/15 to-orange-500/5 border-orange-500/30 hover:border-orange-500/60 hover:from-orange-500/20 shadow-[0_0_20px_#d87c2a20]'
            }
          `}
        >
          {hasError
            ? <MicDenied className={`${icon} text-red-400/60`} />
            : isRecording
              ? <MicOff className={`${icon} text-red-400`} />
              : <Mic     className={`${icon} text-orange-400`} />
          }
        </motion.button>
      </div>

      {/* error message below button */}
      {errorMessage && (
        <motion.p
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-xs text-red-400/80 text-center max-w-[200px] leading-relaxed"
        >
          {errorMessage}
        </motion.p>
      )}
    </div>
  )
}