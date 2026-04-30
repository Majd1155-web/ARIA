/**
 * components/interview/MicButton.tsx
 * Animated microphone button — responsive sizing.
 */

'use client'

import { motion } from 'framer-motion'
import { Mic, MicOff } from 'lucide-react'

interface MicButtonProps {
  isRecording: boolean
  size?:       'lg' | 'sm'
  onClick:     () => void
}

export function MicButton({ isRecording, size = 'lg', onClick }: MicButtonProps) {
  const outer = size === 'lg'
    ? 'w-20 h-20 sm:w-24 sm:h-24 lg:w-28 lg:h-28'
    : 'w-14 h-14 sm:w-16 sm:h-16'

  const icon = size === 'lg'
    ? 'w-7 h-7 sm:w-8 sm:h-8 lg:w-9 lg:h-9'
    : 'w-5 h-5 sm:w-6 sm:h-6'

  return (
    <div className="relative flex items-center justify-center">
      {/* glow ring — only when recording */}
      {isRecording && (
        <motion.div
          className="absolute inset-0 rounded-full bg-red-500/20"
          animate={{ scale: [1, 1.3, 1], opacity: [0.6, 0, 0.6] }}
          transition={{ duration: 1.5, repeat: Infinity, ease: 'easeInOut' }}
        />
      )}

      {/* ambient glow — always present */}
      <div className={`
        absolute inset-0 rounded-full blur-xl opacity-30
        ${isRecording ? 'bg-red-500' : 'bg-orange-500'}
      `} />

      <motion.button
        onClick={onClick}
        whileHover={{ scale: 1.06 }}
        whileTap={{ scale: 0.94 }}
        aria-label={isRecording ? 'Stop recording' : 'Start recording'}
        className={`
          relative ${outer} rounded-full
          flex items-center justify-center
          border transition-all duration-300
          ${isRecording
            ? 'bg-red-500/15 border-red-500/50 shadow-[0_0_30px_#ef444430,inset_0_1px_0_#ef444420]'
            : 'bg-gradient-to-b from-orange-500/15 to-orange-500/5 border-orange-500/30 hover:border-orange-500/60 hover:from-orange-500/20 hover:to-orange-500/10 shadow-[0_0_20px_#d87c2a20,inset_0_1px_0_#d87c2a20]'
          }
        `}
      >
        {isRecording
          ? <MicOff className={`${icon} text-red-400`} />
          : <Mic    className={`${icon} text-orange-400`} />
        }
      </motion.button>
    </div>
  )
}