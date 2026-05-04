/**
 * app/types/index.ts
 * All shared TypeScript types for ARIA frontend.
 */

export type Stage =
  | 'idle'
  | 'recording'
  | 'interview-recording'
  | 'transcribing'
  | 'interviewing'
  | 'generating'
  | 'done'
  | 'error'

export interface LanguageOption {
  code:   string
  name:   string
  native: string
  flag:   string
  rtl:    boolean
}

export interface Message {
  role:      'user' | 'aria'
  content:   string
  timestamp: Date
}

export interface SpecPage {
  name:       string
  purpose:    string
  components: string[]
}

export interface SpecField {
  name: string
  type: 'string' | 'number' | 'boolean' | 'date'
}

export interface SpecDataModel {
  name:   string
  fields: SpecField[]
}

export interface AppSpec {
  app_name:             string
  description:          string
  pages:                SpecPage[]
  features:             string[]
  data_models:          SpecDataModel[]
  language:             string
  clarifying_questions: string[]
}

export interface GeneratedFile {
  path:    string
  content: string
}

export interface InterviewResponse {
  session_id:  string
  transcribed: string
  language:    string
  done:        boolean
  reply:       string | null
  spec:        AppSpec | null
}

export interface GenerateResponse {
  app_id: string
  files:  GeneratedFile[]
  spec:   AppSpec
}

export interface ARIAError {
  error:      string
  message:    string
  request_id: string
  details?:   Record<string, unknown>
}