/**
 * app/constants/index.ts
 * All constants for the ARIA frontend.
 */

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

export const STAGES = {
  IDLE:         'idle',
  RECORDING:    'recording',
  TRANSCRIBING: 'transcribing',
  INTERVIEWING: 'interviewing',
  GENERATING:   'generating',
  DONE:         'done',
  ERROR:        'error',
} as const

export const COPY = {
  HERO_TITLE:       'Describe your app.',
  HERO_HIGHLIGHT:   'We build it.',
  HERO_SUBTITLE:    'Speak naturally — in any language.',
  MIC_IDLE:         'Tap to start speaking',
  MIC_RECORDING:    'Recording — tap to stop',
  MIC_ANSWER:       'Tap mic to answer',
  TEXT_PLACEHOLDER: 'Or type your app idea here...',
  TEXT_ANSWER:      'Type your answer...',
  SEND:             'Send',
  TRANSCRIBING:     'Transcribing...',
  GENERATING:       'Building your app...',
  GENERATING_SUB:   'ARIA is writing every file from scratch',
  DOWNLOAD_ALL:     'Download',
  BUILD_ANOTHER:    'Build another app',
  FOOTER:           'Any language — ARIA understands',
  ARIA_DONE_MSG:    'Perfect. I have everything I need. Building your app now...',
  EDIT_LABEL:       'Edit before sending',
  FEATURES_LABEL:   'Features',
  PAGES_LABEL:      'Pages',
  FILES_GENERATED:  (n: number) => `${n} files generated`,
  APP_READY:        (name: string) => `${name} is ready`,
} as const

export const VARIANTS = {
  fadeInUp: {
    initial: { opacity: 0, y: 24 },
    animate: { opacity: 1, y: 0  },
    exit:    { opacity: 0, y: -16 },
    transition: { duration: 0.35, ease: [0.25, 0.46, 0.45, 0.94] },
  },
  fadeIn: {
    initial: { opacity: 0 },
    animate: { opacity: 1 },
    exit:    { opacity: 0 },
    transition: { duration: 0.25 },
  },
  slideUp: {
    initial: { opacity: 0, y: 12 },
    animate: { opacity: 1, y: 0  },
    transition: { duration: 0.3  },
  },
} as const

export const MAX_TEXT_INPUT_LENGTH = 2000
export const MAX_CODE_TABS         = 10