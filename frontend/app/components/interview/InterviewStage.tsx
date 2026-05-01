/**
 * components/interview/InterviewStage.tsx
 * ----------------------------------------
 * Active interview screen — conversation + input options.
 * Shows chat history, typing indicator, text input, and mic.
 */

'use client'

import { motion }             from 'framer-motion'
import { COPY, VARIANTS }     from '@/app/constants'
import { MicButton }          from './MicButton'
import { TextInput }          from './TextInput'
import { ConversationThread } from './ConversationThread'
import type { Message }       from '@/app/types'
import type { MicError }      from '@/app/hooks/useMicrophone'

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
      {/* chat container */}
      <div className="
        flex flex-col
        bg-gradient-to-b from-white/3 to-transparent
        border border-white/8
        rounded-3xl
        overflow-hidden
        shadow-[0_24px_64px_#00000050,inset_0_1px_0_#ffffff06]
      ">

        {/* header bar */}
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
          <div className="ml-auto flex items-center gap-2">
            {isTyping ? (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-orange-400
                                 shadow-[0_0_6px_#f97316] animate-pulse" />
                <span className="text-[11px] text-orange-400/70">Thinking...</span>
              </>
            ) : (
              <>
                <span className="w-1.5 h-1.5 rounded-full bg-green-400
                                 shadow-[0_0_6px_#4ade80]" />
                <span className="text-[11px] text-white/30">Active</span>
              </>
            )}
          </div>
        </div>

        {/* messages area */}
        <div className="flex-1 px-5 lg:px-7 py-5 lg:py-6">
          <ConversationThread
            messages={messages}
            isTyping={isTyping}
          />
        </div>

        {/* input area */}
        <div className="
          px-5 lg:px-7 pt-4 pb-6
          border-t border-white/6
          bg-white/2
          space-y-4
        ">
          {/* disable input while ARIA is typing */}
          <TextInput
            value={textInput}
            placeholder={isTyping ? 'ARIA is thinking...' : COPY.TEXT_ANSWER}
            onChange={onTextChange}
            onSubmit={onTextSubmit}
            disabled={isTyping}
            variant="chat"
          />

          {/* mic row */}
          <div className="flex items-center gap-4">
            <div className="flex-1 h-px bg-white/6" />
            <div className="flex items-center gap-3">
              <MicButton
                isRecording={isRecording}
                size="sm"
                onClick={onMicPress}
                error={micError}
                errorMessage={micErrorMessage}
              />
              {!micError && (
                <p className={`text-xs transition-colors duration-300 ${
                  isRecording ? 'text-red-400' : 'text-white/30'
                }`}>
                  {isRecording ? COPY.MIC_RECORDING : COPY.MIC_ANSWER}
                </p>
              )}
            </div>
            <div className="flex-1 h-px bg-white/6" />
          </div>
        </div>
      </div>
    </motion.div>
  )
}