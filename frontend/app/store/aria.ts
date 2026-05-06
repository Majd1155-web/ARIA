/**
 * app/store/aria.ts
 * Global state for the ARIA pipeline using Zustand.
 */

import { create } from 'zustand'
import type {
  Stage, Message, AppSpec,
  GeneratedFile, LanguageOption, AppSummary,
} from '@/app/types'

interface ARIAStore {
  // ── pipeline state ────────────────────────────────────────
  stage:            Stage
  sessionId:        string | null
  messages:         Message[]
  transcript:       string
  language:         string
  selectedLanguage: LanguageOption | null
  spec:             AppSpec | null
  generatedFiles:   GeneratedFile[]
  appId:            string | null
  error:            string | null
  isTyping:         boolean

  // ── apps panel state ──────────────────────────────────────
  // Stores the list of previously generated apps.
  // Populated when the user opens the My Apps panel.
  savedApps:       AppSummary[]
  appsLoading:     boolean
  appsError:       string | null

  // ── pipeline actions ──────────────────────────────────────
  setStage:            (stage: Stage) => void
  setSessionId:        (id: string) => void
  addMessage:          (message: Message) => void
  setTranscript:       (text: string) => void
  setLanguage:         (lang: string) => void
  setSelectedLanguage: (lang: LanguageOption | null) => void
  setSpec:             (spec: AppSpec) => void
  setGeneratedFiles:   (files: GeneratedFile[]) => void
  setAppId:            (id: string) => void
  setError:            (error: string | null) => void
  reset:               () => void
  setIsTyping:         (v: boolean) => void

  // ── apps panel actions ────────────────────────────────────
  setSavedApps:    (apps: AppSummary[]) => void
  setAppsLoading:  (v: boolean) => void
  setAppsError:    (error: string | null) => void
  removeApp:       (appId: string) => void  // removes from local list after delete
}

const initial = {
  stage:            'idle' as Stage,
  sessionId:        null,
  messages:         [],
  transcript:       '',
  language:         'en',
  selectedLanguage: null,
  spec:             null,
  generatedFiles:   [],
  appId:            null,
  error:            null,
  isTyping:         false,
  savedApps:        [],
  appsLoading:      false,
  appsError:        null,
}

export const useARIAStore = create<ARIAStore>((set) => ({
  ...initial,

  // ── pipeline actions ──────────────────────────────────────
  setStage:            (stage)  => set({ stage }),
  setSessionId:        (id)     => set({ sessionId: id }),
  addMessage:          (msg)    => set((s) => ({ messages: [...s.messages, msg] })),
  setTranscript:       (text)   => set({ transcript: text }),
  setLanguage:         (lang)   => set({ language: lang }),
  setSelectedLanguage: (lang)   => set({ selectedLanguage: lang }),
  setSpec:             (spec)   => set({ spec }),
  setGeneratedFiles:   (files)  => set({ generatedFiles: files }),
  setAppId:            (id)     => set({ appId: id }),
  setError:            (error)  => set({ error }),
  reset:               ()       => set(initial),
  setIsTyping:         (v)      => set({ isTyping: v }),

  // ── apps panel actions ────────────────────────────────────
  setSavedApps:   (apps)  => set({ savedApps: apps }),
  setAppsLoading: (v)     => set({ appsLoading: v }),
  setAppsError:   (error) => set({ appsError: error }),

  // removes one app from the local list immediately after deletion
  // so the UI updates instantly without a re-fetch
  removeApp: (appId) => set((s) => ({
    savedApps: s.savedApps.filter((a) => a.app_id !== appId),
  })),
}))