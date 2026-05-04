/**
 * components/interview/HeroStage.tsx
 * Initial screen — language selector, mic, text input.
 * Mic is disabled until a language is selected.
 */

'use client'

import { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence }      from 'framer-motion'
import { COPY, VARIANTS, ARIA_LANGUAGES } from '@/app/constants'
import { MicButton }                    from './MicButton'
import { TextInput }                    from './TextInput'
import type { MicError }                from '@/app/hooks/useMicrophone'
import type { LanguageOption }          from '@/app/types'

interface HeroStageProps {
  isRecording:      boolean
  micError?:        MicError | null
  micErrorMessage?: string | null
  textInput:        string
  selectedLanguage: LanguageOption | null
  onLanguageSelect: (lang: LanguageOption) => void
  onMicPress:       () => void
  onTextChange:     (value: string) => void
  onTextSubmit:     () => void
}

export function HeroStage({
  isRecording,
  micError,
  micErrorMessage,
  textInput,
  selectedLanguage,
  onLanguageSelect,
  onMicPress,
  onTextChange,
  onTextSubmit,
}: HeroStageProps) {
  const [isOpen,  setIsOpen]  = useState(false)
  const [search,  setSearch]  = useState('')
  const dropdownRef           = useRef<HTMLDivElement>(null)

  const filtered = search.trim()
    ? ARIA_LANGUAGES.filter(l =>
        l.name.toLowerCase().includes(search.toLowerCase()) ||
        l.native.toLowerCase().includes(search.toLowerCase())
      )
    : ARIA_LANGUAGES

  // close dropdown on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false)
        setSearch('')
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  function handleSelect(lang: LanguageOption) {
    onLanguageSelect(lang)
    setIsOpen(false)
    setSearch('')
  }

  const micEnabled = !!selectedLanguage && !micError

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

      {/* ── Language selector ─────────────────────────────── */}
      <div className="w-full max-w-xs" ref={dropdownRef}>
        <p className="text-xs text-white/30 text-center mb-2 tracking-wide uppercase">
          Select your language to start
        </p>

        {/* trigger button */}
        <button
          onClick={() => setIsOpen(v => !v)}
          className="
            w-full flex items-center justify-between
            px-4 py-3 rounded-xl
            bg-white/5 border border-white/10
            hover:bg-white/8 hover:border-white/20
            transition-all duration-200
            text-left
          "
        >
          {selectedLanguage ? (
            <span className="flex items-center gap-2.5">
              <span className="text-xl leading-none">{selectedLanguage.flag}</span>
              <span className="text-white/90 text-sm font-medium">{selectedLanguage.name}</span>
              <span className="text-white/35 text-sm">{selectedLanguage.native}</span>
            </span>
          ) : (
            <span className="text-white/30 text-sm">{COPY.LANGUAGE_PLACEHOLDER}</span>
          )}
          <motion.span
            animate={{ rotate: isOpen ? 180 : 0 }}
            transition={{ duration: 0.2 }}
            className="text-white/30 text-xs ml-2 flex-shrink-0"
          >
            ▼
          </motion.span>
        </button>

        {/* dropdown */}
        <AnimatePresence>
          {isOpen && (
            <motion.div
              initial={{ opacity: 0, y: -8, scale: 0.97 }}
              animate={{ opacity: 1, y: 0,  scale: 1     }}
              exit={{    opacity: 0, y: -8, scale: 0.97  }}
              transition={{ duration: 0.15 }}
              className="
                absolute z-50 mt-2 w-72
                bg-[#13131f] border border-white/10
                rounded-xl shadow-2xl shadow-black/60
                overflow-hidden
              "
            >
              {/* search */}
              <div className="p-2 border-b border-white/8">
                <input
                  autoFocus
                  type="text"
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                  placeholder={COPY.LANGUAGE_SEARCH}
                  className="
                    w-full bg-white/5 rounded-lg px-3 py-2
                    text-sm text-white/80 placeholder-white/25
                    outline-none border border-transparent
                    focus:border-orange-500/40
                    transition-colors duration-150
                  "
                />
              </div>

              {/* list */}
              <div className="max-h-64 overflow-y-auto overscroll-contain">
                {filtered.length === 0 ? (
                  <p className="text-center text-white/25 text-sm py-6">No languages found</p>
                ) : (
                  filtered.map(lang => (
                    <button
                      key={lang.code}
                      onClick={() => handleSelect(lang)}
                      className={`
                        w-full flex items-center gap-3 px-4 py-2.5
                        text-left transition-colors duration-100
                        ${selectedLanguage?.code === lang.code
                          ? 'bg-orange-500/15 text-orange-300'
                          : 'text-white/70 hover:bg-white/6 hover:text-white/90'
                        }
                      `}
                    >
                      <span className="text-lg leading-none w-6 text-center flex-shrink-0">
                        {lang.flag}
                      </span>
                      <span className="text-sm font-medium flex-shrink-0">{lang.name}</span>
                      <span className="text-xs text-white/30 truncate">{lang.native}</span>
                      {selectedLanguage?.code === lang.code && (
                        <span className="ml-auto text-orange-400 text-xs flex-shrink-0">✓</span>
                      )}
                    </button>
                  ))
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* ── Mic button ───────────────────────────────────── */}
      <div className="flex flex-col items-center gap-4">
        <div className="relative">
          <MicButton
            isRecording={isRecording}
            size="lg"
            onClick={micEnabled ? onMicPress : () => {}}
            error={micError}
            errorMessage={micErrorMessage}
          />
          {/* disabled overlay with tooltip */}
          {!selectedLanguage && (
            <div className="
              absolute inset-0 rounded-full
              flex items-center justify-center
              cursor-not-allowed
            " />
          )}
        </div>

        {!micError && (
          <p className={`text-sm transition-colors duration-300 ${
            !selectedLanguage
              ? 'text-white/15'
              : isRecording
                ? 'text-red-400'
                : 'text-white/25'
          }`}>
            {!selectedLanguage
              ? 'Select a language to enable microphone'
              : isRecording
                ? COPY.MIC_RECORDING
                : COPY.MIC_IDLE
            }
          </p>
        )}
      </div>

      {/* divider */}
      <div className="flex items-center gap-4 w-full max-w-xl">
        <div className="flex-1 h-px bg-gradient-to-r from-transparent to-white/10" />
        <span className="text-xs text-white/20 tracking-widest uppercase">or</span>
        <div className="flex-1 h-px bg-gradient-to-l from-transparent to-white/10" />
      </div>

      {/* text input — always available, no language lock required */}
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