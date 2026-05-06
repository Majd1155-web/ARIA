/**
 * app/page.tsx
 * ARIA pipeline orchestrator — connects components, no UI logic here.
 * All UI lives in components/interview/ and components/apps/.
 */

'use client'

import { useCallback, useState } from 'react'
import { AnimatePresence }       from 'framer-motion'

import { useARIAStore }   from '@/app/store/aria'
import { useMicrophone }  from '@/app/hooks/useMicrophone'
import { COPY }           from '@/app/constants'

import {
  startInterview,
  startInterviewText,
  continueInterview,
  continueInterviewText,
  generateApp,
} from '@/app/services/api'

import { Header }          from '@/app/components/layout/Header'
import { Footer }          from '@/app/components/layout/Footer'
import { LoadingSpinner }  from '@/app/components/shared/LoadingSpinner'
import { ErrorCard }       from '@/app/components/shared/ErrorCard'
import { HeroStage }       from '@/app/components/interview/HeroStage'
import { InterviewStage }  from '@/app/components/interview/InterviewStage'
import { GeneratingStage } from '@/app/components/interview/GeneratingStage'
import { DoneStage }       from '@/app/components/interview/DoneStage'
import { AppsPanel }       from '@/app/components/apps/AppsPanel'

import type {
  GeneratedFile,
  InterviewResponse,
  LanguageOption,
  StoredApp,
} from '@/app/types'

export default function Home() {
  // ── global state ──────────────────────────────────────────
  const {
    stage, messages, spec, generatedFiles, error, isTyping,
    selectedLanguage,
    setStage, setSessionId, addMessage, setTranscript,
    setLanguage, setSelectedLanguage, setSpec, setGeneratedFiles,
    setAppId, setError, setIsTyping, reset,
  } = useARIAStore()

  // ── local state ───────────────────────────────────────────
  const [textInput,      setTextInput]      = useState('')
  const [appsOpen,       setAppsOpen]       = useState(false)

  // ── microphone ────────────────────────────────────────────
  const {
    isRecording,
    isRecordingRef,
    error:        micError,
    errorMessage: micErrorMessage,
    startRecording,
    stopRecording,
  } = useMicrophone()

  // ── language selection ────────────────────────────────────
  // Reads from store — falls back to 'en' if user somehow skips selection
  const getLanguageCode = useCallback((): string => {
    return useARIAStore.getState().selectedLanguage?.code ?? 'en'
  }, [])

  const handleLanguageSelect = useCallback((lang: LanguageOption) => {
    setSelectedLanguage(lang)
    setLanguage(lang.code)
  }, [setSelectedLanguage, setLanguage])

  // ── apps panel ────────────────────────────────────────────

  // Opens a previously generated app directly into the Done screen.
  // Loads the full spec and files from the StoredApp into global state,
  // then switches the stage to 'done' so DoneStage renders immediately.
  const handleOpenStoredApp = useCallback((app: StoredApp) => {
    setSpec(app.spec)
    setGeneratedFiles(app.files)
    setAppId(app.app_id)
    setAppsOpen(false)
    setStage('done')
  }, [setSpec, setGeneratedFiles, setAppId, setStage])

  // ── generate app ──────────────────────────────────────────
  const handleGenerate = useCallback(async (sid: string) => {
    try {
      const res = await generateApp(sid)
      setGeneratedFiles(res.files)
      setAppId(res.app_id)
      setStage('done')
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : 'Code generation failed. Please try again.'
      )
      setStage('error')
    }
  }, [setGeneratedFiles, setAppId, setStage, setError])

  // ── process backend interview response ────────────────────
  const processResponse = useCallback(async (
    res: InterviewResponse,
    isFirst: boolean
  ) => {
    if (isFirst) {
      setSessionId(res.session_id)
      setTranscript(res.transcribed)
      setLanguage(res.language)
    }

    if (res.done && res.spec) {
      // interview is complete and ARIA has returned the final spec — move to generating stage and kick off generation
      setSpec(res.spec)
      addMessage({
        role:      'aria',
        content:   COPY.ARIA_DONE_MSG,
        timestamp: new Date(),
      })
      setStage('generating')
      await handleGenerate(res.session_id)
    } else if (res.reply) {
      // ARIA's reply to the user's latest message — add to chat and stay in interviewing stage
      addMessage({
        role:      'aria',
        content:   res.reply,
        timestamp: new Date(),
      })
      setStage('interviewing')
    }
  }, [
    setSessionId, setTranscript, setLanguage,
    setSpec, addMessage, setStage, handleGenerate,
  ])

  // ── mic handler ───────────────────────────────────────────
  const handleMicPress = useCallback(async () => {
    if (isRecordingRef.current) {
      // stop recording and send to backend
      const curSession  = useARIAStore.getState().sessionId
      const isFirstTurn = curSession === null
      const lang        = getLanguageCode()

      const blob = await stopRecording()
      setStage('transcribing')

      try {
        if (isFirstTurn) {
          // no session yet — start the interview
          const res = await startInterview(blob, lang)
          addMessage({ role: 'user', content: res.transcribed, timestamp: new Date() })
          setIsTyping(true)
          await processResponse(res, true)
        } else {
          // session exists — continue the interview
          const res = await continueInterview(curSession, blob, lang)
          addMessage({ role: 'user', content: res.transcribed, timestamp: new Date() })
          setIsTyping(true)
          await processResponse({ ...res, session_id: curSession }, false)
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.')
        setStage('error')
      } finally {
        setIsTyping(false)
      }
    } else {
      // start recording
      const curSession = useARIAStore.getState().sessionId
      await startRecording()
      setStage(curSession ? 'interview-recording' : 'recording')
    }
  }, [
    isRecordingRef, stopRecording, startRecording, getLanguageCode,
    setStage, setError, setIsTyping, addMessage, processResponse,
  ])

  // ── text handler ──────────────────────────────────────────
  const handleTextSubmit = useCallback(async () => {
    const text = textInput.trim()
    if (!text) return

    const curStage   = useARIAStore.getState().stage
    const curSession = useARIAStore.getState().sessionId
    const lang       = getLanguageCode()

    setTextInput('')
    addMessage({ role: 'user', content: text, timestamp: new Date() })

    // show transcribing briefly then switch to interviewing
    // so the typing indicator appears in the chat
    setStage('interviewing')
    setIsTyping(true)

    try {
      if (curStage === 'idle' || (curStage === 'interviewing' && !curSession)) {
        const res = await startInterviewText(text, lang)
        await processResponse(res, true)
      } else if (curStage === 'interviewing' && curSession) {
        const res = await continueInterviewText(curSession, text, lang)
        await processResponse({ ...res, session_id: curSession }, false)
      } else {
        // fallback — treat as first message
        const res = await startInterviewText(text, lang)
        await processResponse(res, true)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.')
      setStage('error')
    } finally {
      setIsTyping(false)
    }
  }, [
    textInput, getLanguageCode, setStage, setIsTyping,
    setError, addMessage, processResponse,
  ])

  // ── download generated files ──────────────────────────────
  const handleDownload = useCallback(() => {
    generatedFiles.forEach((f: GeneratedFile) => {
      const blob = new Blob([f.content], { type: 'text/plain' })
      const url  = URL.createObjectURL(blob)
      const a    = document.createElement('a')
      a.href     = url
      a.download = f.path.replace('/', '_')
      a.click()
      URL.revokeObjectURL(url)
    })
  }, [generatedFiles])

  // ── render ────────────────────────────────────────────────
  return (
    <div className="min-h-screen flex flex-col bg-[#080810]">

      {/* header — always visible, passes apps handler */}
      <Header onAppsClick={() => setAppsOpen(true)} />

      {/* My Apps slide-in panel */}
      <AnimatePresence>
        {appsOpen && (
          <AppsPanel
            onOpenApp={handleOpenStoredApp}
            onClose={() => setAppsOpen(false)}
          />
        )}
      </AnimatePresence>

      {/* ambient background glows */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden -z-10">
        <div className="
          absolute top-1/4 left-1/2 -translate-x-1/2
          w-64 sm:w-96 lg:w-[32rem]
          h-64 sm:h-96 lg:h-[32rem]
          bg-orange-500/4 rounded-full blur-3xl
        " />
        <div className="
          absolute bottom-1/4 left-1/4
          w-48 sm:w-72 h-48 sm:h-72
          bg-purple-500/3 rounded-full blur-3xl
        " />
      </div>

      <main className="
        flex-1 flex flex-col items-center justify-center
        px-4 sm:px-6 lg:px-8
        py-6 sm:py-10
        w-full overflow-hidden
      ">
        <div className="
          w-full
          max-w-sm sm:max-w-2xl lg:max-w-3xl xl:max-w-4xl
          mx-auto
        ">
          <AnimatePresence mode="wait">

            {/* idle or recording from hero — show hero */}
            {(stage === 'idle' || stage === 'recording') && (
              <HeroStage
                key="hero"
                isRecording={isRecording}
                micError={micError}
                micErrorMessage={micErrorMessage}
                textInput={textInput}
                selectedLanguage={selectedLanguage}
                onLanguageSelect={handleLanguageSelect}
                onMicPress={handleMicPress}
                onTextChange={setTextInput}
                onTextSubmit={handleTextSubmit}
              />
            )}

            {/* transcribing — show spinner */}
            {stage === 'transcribing' && (
              <LoadingSpinner key="transcribing" message={COPY.TRANSCRIBING} />
            )}

            {/* interviewing OR recording from interview — stay on chat */}
            {(stage === 'interviewing' || stage === 'interview-recording') && (
              <InterviewStage
                key="interviewing"
                messages={messages}
                isRecording={isRecording}
                isTyping={isTyping}
                textInput={textInput}
                micError={micError}
                micErrorMessage={micErrorMessage}
                onMicPress={handleMicPress}
                onTextChange={setTextInput}
                onTextSubmit={handleTextSubmit}
              />
            )}

            {/* generating — show spinner with app name */}
            {stage === 'generating' && (
              <GeneratingStage key="generating" spec={spec} />
            )}

            {/* done — show results */}
            {stage === 'done' && spec && (
              <DoneStage
                key="done"
                spec={spec}
                generatedFiles={generatedFiles}
                onDownload={handleDownload}
                onReset={reset}
              />
            )}

            {/* error — show error card */}
            {stage === 'error' && (
              <ErrorCard
                key="error"
                message={error ?? 'An unexpected error occurred.'}
                onRetry={reset}
              />
            )}

          </AnimatePresence>
        </div>
      </main>

      <Footer />
    </div>
  )
}