/**
 * app/store/aria.ts
 * Global state for the ARIA pipeline using Zustand.
 */

import { create } from 'zustand'
import type { Stage, Message, AppSpec, GeneratedFile } from '@/app/types'

interface ARIAStore {
  stage:          Stage
  sessionId:      string | null
  messages:       Message[]
  transcript:     string
  language:       string
  spec:           AppSpec | null
  generatedFiles: GeneratedFile[]
  appId:          string | null
  error:          string | null
  isTyping: boolean

  setStage:          (stage: Stage) => void
  setSessionId:      (id: string) => void
  addMessage:        (message: Message) => void
  setTranscript:     (text: string) => void
  setLanguage:       (lang: string) => void
  setSpec:           (spec: AppSpec) => void
  setGeneratedFiles: (files: GeneratedFile[]) => void
  setAppId:          (id: string) => void
  setError:          (error: string | null) => void
  reset:             () => void
  setIsTyping: (v: boolean) => void
}

const initial = {
  stage:          'idle' as Stage,
  sessionId:      null,
  messages:       [],
  transcript:     '',
  language:       'en',
  spec:           null,
  generatedFiles: [],
  appId:          null,
  error:          null,
  isTyping: false,
}

export const useARIAStore = create<ARIAStore>((set) => ({
  ...initial,
  setStage:          (stage)   => set({ stage }),
  setSessionId:      (id)      => set({ sessionId: id }),
  addMessage:        (message) => set((s) => ({ messages: [...s.messages, message] })),
  setTranscript:     (text)    => set({ transcript: text }),
  setLanguage:       (lang)    => set({ language: lang }),
  setSpec:           (spec)    => set({ spec }),
  setGeneratedFiles: (files)   => set({ generatedFiles: files }),
  setAppId:          (id)      => set({ appId: id }),
  setError:          (error)   => set({ error }),
  reset:             ()        => set(initial),
  setIsTyping: (v) => set({ isTyping: v }),
}))