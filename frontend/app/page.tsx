/**
 * app/page.tsx
 * ARIA pipeline orchestrator — connects components, no UI logic here.
 */

'use client'

import { useCallback, useState } from 'react'
import { AnimatePresence }       from 'framer-motion'

import { useARIAStore }   from '@/app/store/aria'
import { useMicrophone }  from '@/app/hooks/useMicrophone'
import { COPY }           from '@/app/constants'

import {
  startInterview, startInterviewText,
  continueInterview, continueInterviewText,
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

import type { GeneratedFile, InterviewResponse } from '@/app/types'

export default function Home() {
  const {
    stage, messages, spec, generatedFiles, error,
    setStage, setSessionId, addMessage, setTranscript,
    setLanguage, setSpec, setGeneratedFiles, setAppId, setError, reset,
  } = useARIAStore()

  const [textInput, setTextInput] = useState('')
  const { isRecording, isRecordingRef, startRecording, stopRecording } = useMicrophone()

  // ── generate ─────────────────────────────────────────────
  const handleGenerate = useCallback(async (sid: string) => {
    try {
      const res = await generateApp(sid)
      setGeneratedFiles(res.files)
      setAppId(res.app_id)
      setStage('done')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Code generation failed. Please try again.')
      setStage('error')
    }
  }, [setGeneratedFiles, setAppId, setStage, setError])

  // ── process interview response ────────────────────────────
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
      setSpec(res.spec)
      addMessage({ role: 'aria', content: COPY.ARIA_DONE_MSG, timestamp: new Date() })
      setStage('generating')
      await handleGenerate(res.session_id)
    } else if (res.reply) {
      addMessage({ role: 'aria', content: res.reply, timestamp: new Date() })
      setStage('interviewing')
    }
  }, [setSessionId, setTranscript, setLanguage, setSpec,
      addMessage, setStage, handleGenerate])

  // ── mic ───────────────────────────────────────────────────
  const handleMicPress = useCallback(async () => {
    if (isRecordingRef.current) {
      const blob       = await stopRecording()
      const curStage   = useARIAStore.getState().stage
      const curSession = useARIAStore.getState().sessionId
      setStage('transcribing')
      try {
        if (curStage === 'idle' || curStage === 'recording') {
          const res = await startInterview(blob)
          addMessage({ role: 'user', content: res.transcribed, timestamp: new Date() })
          await processResponse(res, true)
        } else if (curStage === 'interviewing' && curSession) {
          const res = await continueInterview(curSession, blob)
          addMessage({ role: 'user', content: res.transcribed, timestamp: new Date() })
          await processResponse({ ...res, session_id: curSession }, false)
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.')
        setStage('error')
      }
    } else {
      await startRecording()
      setStage('recording')
    }
  }, [isRecordingRef, stopRecording, startRecording,
      setStage, setError, addMessage, processResponse])

  // ── text ──────────────────────────────────────────────────
  const handleTextSubmit = useCallback(async () => {
    const text       = textInput.trim()
    if (!text) return
    const curStage   = useARIAStore.getState().stage
    const curSession = useARIAStore.getState().sessionId

    setTextInput('')
    addMessage({ role: 'user', content: text, timestamp: new Date() })
    setStage('transcribing')

    try {
      if (curStage === 'idle' || curStage === 'transcribing') {
        const res = await startInterviewText(text)
        await processResponse(res, true)
      } else if (curStage === 'interviewing' && curSession) {
        const res = await continueInterviewText(curSession, text)
        await processResponse({ ...res, session_id: curSession }, false)
      }
 } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.')
      setStage('error')
    }
  }, [textInput, setStage, setError, addMessage, processResponse])

  // ── download ──────────────────────────────────────────────
  const handleDownload = useCallback(() => {
    generatedFiles.forEach((f: GeneratedFile) => {
      const blob = new Blob([f.content], { type: 'text/plain' })
      const url  = URL.createObjectURL(blob)
      const a    = document.createElement('a')
      a.href = url; a.download = f.path.replace('/', '_'); a.click()
      URL.revokeObjectURL(url)
    })
  }, [generatedFiles])

  // ── render ────────────────────────────────────────────────
  return (
    <div className="min-h-screen flex flex-col bg-[#080810]">
      <Header />

      {/* background glow */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden -z-10">
        <div className="
          absolute top-1/4 left-1/2 -translate-x-1/2
          w-64 sm:w-96 lg:w-[32rem] h-64 sm:h-96 lg:h-[32rem]
          bg-orange-500/4 rounded-full blur-3xl
        " />
        <div className="
          absolute bottom-1/4 left-1/4
          w-48 sm:w-72 h-48 sm:h-72
          bg-purple-500/3 rounded-full blur-3xl
        " />
      </div>

      {/* main */}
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

            {(stage === 'idle' || stage === 'recording') && (
              <HeroStage
                isRecording={isRecording}
                textInput={textInput}
                onMicPress={handleMicPress}
                onTextChange={setTextInput}
                onTextSubmit={handleTextSubmit}
              />
            )}

            {stage === 'transcribing' && (
              <LoadingSpinner key="transcribing" message={COPY.TRANSCRIBING} />
            )}

            {stage === 'interviewing' && (
              <InterviewStage
                messages={messages}
                isRecording={isRecording}
                textInput={textInput}
                onMicPress={handleMicPress}
                onTextChange={setTextInput}
                onTextSubmit={handleTextSubmit}
              />
            )}

            {stage === 'generating' && (
              <GeneratingStage spec={spec} />
            )}

            {stage === 'done' && spec && (
              <DoneStage
                spec={spec}
                generatedFiles={generatedFiles}
                onDownload={handleDownload}
                onReset={reset}
              />
            )}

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