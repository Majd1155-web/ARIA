/**
 * app/services/api.ts
 * All HTTP calls to the ARIA backend.
 */

import { API_BASE_URL } from '@/app/constants'
import type { InterviewResponse, GenerateResponse } from '@/app/types'

async function apiFetch<T>(path: string, options: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, options)

  if (!res.ok) {
    try {
      const err = await res.json()
      // use the "message" field from ARIA's standard error shape
      const message = err.message ?? err.detail ?? `Request failed: ${res.status}`
      throw new Error(message)
    } catch (parseError) {
      // if JSON parsing itself fails, use status code
      if (parseError instanceof Error && parseError.message !== `Request failed: ${res.status}`) {
        throw parseError
      }
      throw new Error(`Request failed: ${res.status}`)
    }
  }

  return res.json()
}

export async function startInterview(audioBlob: Blob): Promise<InterviewResponse> {
  const form = new FormData()
  form.append('audio', audioBlob, 'recording.webm')
  return apiFetch<InterviewResponse>('/interview/start', { method: 'POST', body: form })
}

export async function startInterviewText(text: string): Promise<InterviewResponse> {
  return apiFetch<InterviewResponse>('/interview/start-text', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
}

export async function continueInterview(sessionId: string, audioBlob: Blob): Promise<InterviewResponse> {
  const form = new FormData()
  form.append('audio', audioBlob, 'recording.webm')
  return apiFetch<InterviewResponse>(`/interview/continue/${sessionId}`, { method: 'POST', body: form })
}

export async function continueInterviewText(sessionId: string, text: string): Promise<InterviewResponse> {
  return apiFetch<InterviewResponse>(`/interview/continue-text/${sessionId}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
}

export async function generateApp(sessionId: string): Promise<GenerateResponse> {
  return apiFetch<GenerateResponse>(`/interview/generate/${sessionId}`, { method: 'POST' })
}