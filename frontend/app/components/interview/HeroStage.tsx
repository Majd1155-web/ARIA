/**
 * components/interview/HeroStage.tsx
 * Initial screen — hero text, mic, text input.
 */

'use client'

import { motion }         from 'framer-motion'
import { COPY, VARIANTS } from '@/app/constants'
import { MicButton }      from './MicButton'
import { TextInput }      from './TextInput'
import type { MicError }  from '@/app/hooks/useMicrophone'

interface HeroStageProps {
  isRecording:      boolean
  micError?:        MicError | null
  micErrorMessage?: string | null
  textInput:        string
  onMicPress:       () => void
  onTextChange:     (value: string) => void
  onTextSubmit:     () => void
}

export function HeroStage({
  isRecording,
  micError,
  micErrorMessage,
  textInput,
  onMicPress,
  onTextChange,
  onTextSubmit,
}: HeroStageProps) {
  return (
    <motion.div
      key="hero"
      {...VARIANTS.fadeInUp}
      className="flex flex-col items-center gap-8 lg:gap-10 w-full"
    >
      {/* headline */}
      <div className="text-center space-y-3">
        <h1 className="
          text-4xl sm:text-5xl lg:text-6xl xl:text-7xl
          font-light tracking-tight text-white/90 leading-[1.1]
        ">
          {COPY.HERO_TITLE}
          <br />
          <span className="
            font-semibold text-transparent bg-clip-text
            bg-gradient-to-r from-orange-400 via-amber-300 to-orange-500
          ">
            {COPY.HERO_HIGHLIGHT}
          </span>
        </h1>
        <p className="text-base lg:text-lg text-white/35 max-w-sm mx-auto leading-relaxed">
          {COPY.HERO_SUBTITLE}
        </p>
      </div>

      {/* mic button — shows error state if permission denied */}
      <div className="flex flex-col items-center gap-4">
        <MicButton
          isRecording={isRecording}
          size="lg"
          onClick={onMicPress}
          error={micError}
          errorMessage={micErrorMessage}
        />
        {!micError && (
          <p className={`text-sm transition-colors duration-300 ${
            isRecording ? 'text-red-400' : 'text-white/25'
          }`}>
            {isRecording ? COPY.MIC_RECORDING : COPY.MIC_IDLE}
          </p>
        )}
      </div>

      {/* divider */}
      <div className="flex items-center gap-4 w-full max-w-xl">
        <div className="flex-1 h-px bg-gradient-to-r from-transparent to-white/10" />
        <span className="text-xs text-white/20 tracking-widest uppercase">or</span>
        <div className="flex-1 h-px bg-gradient-to-l from-transparent to-white/10" />
      </div>

      {/* text input */}
      <div className="w-full max-w-xl">
        <TextInput
          value={textInput}
          placeholder={COPY.TEXT_PLACEHOLDER}
          onChange={onTextChange}
          onSubmit={onTextSubmit}
          variant="hero"
        />
        <p className="text-center text-xs text-white/15 mt-2.5">
          Press Enter or click Send
        </p>
      </div>
    </motion.div>
  )
}