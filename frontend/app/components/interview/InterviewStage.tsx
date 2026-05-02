/**
 * components/interview/InterviewStage.tsx
 * Active interview screen — conversation + inline voice recording.
 * Voice recording shows WhatsApp-style inline bar, not a big button.
 */

'use client'

import { useState, useEffect, useRef } from 'react'
import { motion, AnimatePresence }     from 'framer-motion'
import { Mic, Send }                   from 'lucide-react'
import { COPY, VARIANTS }              from '@/app/constants'
import { TextInput }                   from './TextInput'
import { ConversationThread }          from './ConversationThread'
import type { Message }                from '@/app/types'
import type { MicError }               from '@/app/hooks/useMicrophone'

// fixed waveform heights — no Math.random() to avoid hydration errors
const WAVEFORM_HEIGHTS = [
  4, 10, 6, 14, 8, 16, 5, 12, 9, 18,
  6, 14, 4, 10, 7, 15, 5, 12, 8, 16,
  4, 10, 6, 14, 8, 16, 5, 12, 9, 18,
]

interface InterviewStageProps {
  messages:        Message[]
  isRecording:     boolean
  isTyping:        boolean
  textInput:       string
  micError?:       MicError | null
  micErrorMessage?:string | null
  onMicPress:      () => void
  onTextChange:    (value: string) => void
  onTextSubmit:    () => void
}


// ── Recording timer ──────────────────────────────────────────
function useRecordingTimer(isRecording: boolean): string {
  const [seconds, setSeconds] = useState(0)
  const secondsRef = useRef(0)

  useEffect(() => {
    if (!isRecording) {
      secondsRef.current = 0
      const reset = setTimeout(() => setSeconds(0), 0)
      return () => clearTimeout(reset)
    }

    // reset ref without touching state synchronously
    secondsRef.current = 0

    const interval = setInterval(() => {
      secondsRef.current += 1
      setSeconds(secondsRef.current)
    }, 1000)

    return () => {
      clearInterval(interval)
    }
  }, [isRecording])

  const mm = String(Math.floor(seconds / 60)).padStart(2, '0')
  const ss = String(seconds % 60).padStart(2, '0')
  return `${mm}:${ss}`
}


// ── Inline recording bar ─────────────────────────────────────
function RecordingBar({
  onStop,
}: {
  onStop: () => void
}) {
  const timer = useRecordingTimer(true)

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1   }}
      exit={{    opacity: 0, scale: 0.98 }}
      transition={{ duration: 0.15 }}
      className="
        flex items-center gap-3
        bg-red-500/8 border border-red-500/20
        rounded-2xl px-4 py-3
      "
    >
      {/* pulsing red dot + timer */}
      <div className="flex items-center gap-2 flex-shrink-0">
        <motion.div
          className="w-2 h-2 rounded-full bg-red-400 flex-shrink-0"
          animate={{ opacity: [1, 0.3, 1] }}
          transition={{ duration: 1, repeat: Infinity, ease: 'easeInOut' }}
        />
        <span className="text-red-400 text-xs font-mono font-medium w-9">
          {timer}
        </span>
      </div>

      {/* waveform — fixed heights, animated opacity/scale */}
      <div className="flex-1 flex items-center justify-center gap-0.5 h-6 overflow-hidden">
        {WAVEFORM_HEIGHTS.map((height, i) => (
          <motion.div
            key={i}
            className="w-0.5 rounded-full bg-red-400/60 flex-shrink-0"
            style={{ height: `${height}px` }}
            animate={{ scaleY: [0.4, 1, 0.4] }}
            transition={{
              duration:   0.6 + (i % 5) * 0.1,
              repeat:     Infinity,
              delay:      (i % 8) * 0.08,
              ease:       'easeInOut',
            }}
          />
        ))}
      </div>

      {/* stop and send */}
      <motion.button
        onClick={onStop}
        whileHover={{ scale: 1.05 }}
        whileTap={{   scale: 0.95 }}
        aria-label="Stop recording and send"
        className="
          flex-shrink-0 w-9 h-9 rounded-xl
          flex items-center justify-center
          bg-red-500/20 hover:bg-red-500/35
          border border-red-500/30 hover:border-red-500/55
          text-red-400 hover:text-red-300
          transition-all duration-200
          shadow-[0_0_12px_#ef444420]
        "
      >
        <Send className="w-4 h-4" />
      </motion.button>
    </motion.div>
  )
}


// ── Main component ───────────────────────────────────────────
export function InterviewStage({
  messages,
  isRecording,
  isTyping,
  textInput,
  micError,
  micErrorMessage,
  onMicPress,
  onTextChange,
  onTextSubmit,
}: InterviewStageProps) {
  return (
    <motion.div
      key="interview"
      {...VARIANTS.fadeInUp}
      className="flex flex-col w-full"
    >
      <div className="
        flex flex-col
        bg-gradient-to-b from-white/3 to-transparent
        border border-white/8
        rounded-3xl overflow-hidden
        shadow-[0_24px_64px_#00000050,inset_0_1px_0_#ffffff06]
      ">

        {/* ── header ── */}
        <div className="
          flex items-center gap-3
          px-6 py-4
          border-b border-white/6
          bg-white/2
        ">
          <div className="
            w-8 h-8 rounded-full flex-shrink-0
            bg-gradient-to-b from-orange-500/40 to-orange-600/20
            border border-orange-500/30
            shadow-[0_0_12px_#d87c2a30]
            flex items-center justify-center
            text-[10px] font-bold text-orange-300
          ">
            A
          </div>
          <div>
            <p className="text-sm font-semibold text-white/85 tracking-wide">
              ARIA
            </p>
            <p className="text-[11px] text-white/30">
              Adaptive Reality Intelligence Architect
            </p>
          </div>

          {/* status indicator */}
          <div className="ml-auto flex items-center gap-2">
            {isRecording ? (
              <>
                <motion.span
                  className="w-1.5 h-1.5 rounded-full bg-red-400 flex-shrink-0"
                  animate={{ opacity: [1, 0.3, 1] }}
                  transition={{ duration: 1, repeat: Infinity }}
                />
                <span className="text-[11px] text-red-400/80">Recording</span>
              </>
            ) : isTyping ? (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-orange-400
                                 shadow-[0_0_6px_#f97316] animate-pulse
                                 flex-shrink-0" />
                <span className="text-[11px] text-orange-400/70">Thinking...</span>
              </>
            ) : (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-green-400
                                 shadow-[0_0_6px_#4ade80]
                                 flex-shrink-0" />
                <span className="text-[11px] text-white/30">Active</span>
              </>
            )}
          </div>
        </div>

        {/* ── messages ── */}
        <div className="flex-1 px-5 lg:px-7 py-5 lg:py-6">
          <ConversationThread
            messages={messages}
            isTyping={isTyping}
          />
        </div>

        {/* ── input area ── */}
        <div className="
          px-5 lg:px-7 pt-4 pb-6
          border-t border-white/6
          bg-white/2
          space-y-3
        ">
          <AnimatePresence mode="wait">
            {isRecording ? (
              /* WhatsApp-style inline recording bar */
              <RecordingBar
                key="recording-bar"
                onStop={onMicPress}
              />
            ) : (
              /* Normal input row — mic icon + text input */
              <motion.div
                key="input-row"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{    opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="flex items-center gap-2"
              >
                {/* compact mic button */}
                <motion.button
                  onClick={onMicPress}
                  whileHover={{ scale: 1.06 }}
                  whileTap={{   scale: 0.94 }}
                  disabled={!!micError || isTyping}
                  title={micErrorMessage ?? 'Record a voice message'}
                  aria-label="Record voice message"
                  className={`
                    flex-shrink-0 w-10 h-10 rounded-xl
                    flex items-center justify-center
                    border transition-all duration-200
                    disabled:opacity-30 disabled:cursor-not-allowed
                    ${micError
                      ? 'bg-red-500/10 border-red-500/20 text-red-400/50'
                      : 'bg-white/5 border-white/10 text-white/40 hover:text-orange-400 hover:border-orange-500/40 hover:bg-orange-500/8'
                    }
                  `}
                >
                  <Mic className="w-4 h-4" />
                </motion.button>

                {/* text input takes remaining space */}
                <div className="flex-1 min-w-0">
                  <TextInput
                    value={textInput}
                    placeholder={isTyping ? 'ARIA is thinking...' : COPY.TEXT_ANSWER}
                    onChange={onTextChange}
                    onSubmit={onTextSubmit}
                    disabled={isTyping}
                    variant="chat"
                  />
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* mic permission error */}
          {micError && micErrorMessage && !isRecording && (
            <motion.p
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1,  y: 0  }}
              className="text-xs text-red-400/70 text-center leading-relaxed"
            >
              {micErrorMessage}
            </motion.p>
          )}
        </div>

      </div>
    </motion.div>
  )
}