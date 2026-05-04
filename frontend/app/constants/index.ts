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
  LANGUAGE_PLACEHOLDER: 'Select your language...',
  LANGUAGE_SEARCH:      'Search languages...',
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

// ── Languages ────────────────────────────────────────────────

export interface LanguageOption {
  code:   string   // ISO 639-1 code sent to backend
  name:   string   // English name
  native: string   // native name
  flag:   string   // emoji flag
  rtl:    boolean
}

/**
 * All languages ARIA supports for voice input.
 * Deepgram handles the first group — fast, accurate with explicit hint.
 * Whisper handles the rest — slower but covers everything.
 */
export const ARIA_LANGUAGES: LanguageOption[] = [
  // ── Deepgram Nova-2 supported ──────────────────────────────
  { code: 'en',    name: 'English',            native: 'English',          flag: '🇬🇧', rtl: false },
  { code: 'es',    name: 'Spanish',            native: 'Español',          flag: '🇪🇸', rtl: false },
  { code: 'fr',    name: 'French',             native: 'Français',         flag: '🇫🇷', rtl: false },
  { code: 'de',    name: 'German',             native: 'Deutsch',          flag: '🇩🇪', rtl: false },
  { code: 'pt',    name: 'Portuguese',         native: 'Português',        flag: '🇵🇹', rtl: false },
  { code: 'hi',    name: 'Hindi',              native: 'हिन्दी',            flag: '🇮🇳', rtl: false },
  { code: 'ja',    name: 'Japanese',           native: '日本語',            flag: '🇯🇵', rtl: false },
  { code: 'ko',    name: 'Korean',             native: '한국어',            flag: '🇰🇷', rtl: false },
  { code: 'zh',    name: 'Chinese',            native: '中文',              flag: '🇨🇳', rtl: false },
  { code: 'ru',    name: 'Russian',            native: 'Русский',          flag: '🇷🇺', rtl: false },
  { code: 'tr',    name: 'Turkish',            native: 'Türkçe',           flag: '🇹🇷', rtl: false },
  { code: 'it',    name: 'Italian',            native: 'Italiano',         flag: '🇮🇹', rtl: false },
  { code: 'nl',    name: 'Dutch',              native: 'Nederlands',       flag: '🇳🇱', rtl: false },
  { code: 'sv',    name: 'Swedish',            native: 'Svenska',          flag: '🇸🇪', rtl: false },
  { code: 'no',    name: 'Norwegian',          native: 'Norsk',            flag: '🇳🇴', rtl: false },
  { code: 'da',    name: 'Danish',             native: 'Dansk',            flag: '🇩🇰', rtl: false },
  { code: 'id',    name: 'Indonesian',         native: 'Bahasa Indonesia', flag: '🇮🇩', rtl: false },
  { code: 'pl',    name: 'Polish',             native: 'Polski',           flag: '🇵🇱', rtl: false },
  { code: 'uk',    name: 'Ukrainian',          native: 'Українська',       flag: '🇺🇦', rtl: false },
  { code: 'ro',    name: 'Romanian',           native: 'Română',           flag: '🇷🇴', rtl: false },
  { code: 'bg',    name: 'Bulgarian',          native: 'Български',        flag: '🇧🇬', rtl: false },
  { code: 'cs',    name: 'Czech',              native: 'Čeština',          flag: '🇨🇿', rtl: false },
  { code: 'sk',    name: 'Slovak',             native: 'Slovenčina',       flag: '🇸🇰', rtl: false },
  { code: 'hu',    name: 'Hungarian',          native: 'Magyar',           flag: '🇭🇺', rtl: false },
  { code: 'fi',    name: 'Finnish',            native: 'Suomi',            flag: '🇫🇮', rtl: false },
  { code: 'ca',    name: 'Catalan',            native: 'Català',           flag: '🏴', rtl: false },
  { code: 'ta',    name: 'Tamil',              native: 'தமிழ்',            flag: '🇮🇳', rtl: false },
  { code: 'te',    name: 'Telugu',             native: 'తెలుగు',           flag: '🇮🇳', rtl: false },
  { code: 'ms',    name: 'Malay',              native: 'Bahasa Melayu',    flag: '🇲🇾', rtl: false },
  { code: 'th',    name: 'Thai',               native: 'ภาษาไทย',          flag: '🇹🇭', rtl: false },
  { code: 'vi',    name: 'Vietnamese',         native: 'Tiếng Việt',       flag: '🇻🇳', rtl: false },
  // ── Whisper only (not supported by Deepgram) ───────────────
  { code: 'ar',    name: 'Arabic',             native: 'العربية',          flag: '🇸🇦', rtl: true  },
  { code: 'he',    name: 'Hebrew',             native: 'עברית',            flag: '🇮🇱', rtl: true  },
  { code: 'fa',    name: 'Persian',            native: 'فارسی',            flag: '🇮🇷', rtl: true  },
  { code: 'ur',    name: 'Urdu',               native: 'اردو',             flag: '🇵🇰', rtl: true  },
  { code: 'bn',    name: 'Bengali',            native: 'বাংলা',            flag: '🇧🇩', rtl: false },
  { code: 'gu',    name: 'Gujarati',           native: 'ગુજરાતી',          flag: '🇮🇳', rtl: false },
  { code: 'kn',    name: 'Kannada',            native: 'ಕನ್ನಡ',            flag: '🇮🇳', rtl: false },
  { code: 'ml',    name: 'Malayalam',          native: 'മലയാളം',           flag: '🇮🇳', rtl: false },
  { code: 'pa',    name: 'Punjabi',            native: 'ਪੰਜਾਬੀ',           flag: '🇮🇳', rtl: false },
  { code: 'mr',    name: 'Marathi',            native: 'मराठी',            flag: '🇮🇳', rtl: false },
]

/**
 * Set of language codes handled by Deepgram Nova-2.
 * Everything outside this set goes to Whisper.
 */
export const DEEPGRAM_SUPPORTED = new Set([
  'en', 'es', 'fr', 'de', 'pt', 'hi', 'ja', 'ko', 'zh',
  'ru', 'tr', 'it', 'nl', 'sv', 'no', 'da', 'id', 'pl',
  'uk', 'ro', 'bg', 'cs', 'sk', 'hu', 'fi', 'ca', 'ta',
  'te', 'ms', 'th', 'vi',
])