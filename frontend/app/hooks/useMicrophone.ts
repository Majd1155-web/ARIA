/**
 * app/hooks/useMicrophone.ts
 * Microphone recording hook with ref-based state to avoid stale closures.
 */

import { useRef, useState, useCallback } from 'react'

export function useMicrophone() {
  const mediaRecorder  = useRef<MediaRecorder | null>(null)
  const audioChunks    = useRef<Blob[]>([])
  const isRecordingRef = useRef(false)

  const [isRecording, setIsRecording] = useState(false)
  const [error, setError]             = useState<string | null>(null)

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      mediaRecorder.current = new MediaRecorder(stream)
      audioChunks.current   = []

      mediaRecorder.current.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.current.push(e.data)
      }

      mediaRecorder.current.start()
      isRecordingRef.current = true
      setIsRecording(true)
      setError(null)
    } catch {
      setError('Microphone access denied. Please allow microphone access.')
    }
  }, [])

  const stopRecording = useCallback((): Promise<Blob> => {
    return new Promise((resolve, reject) => {
      if (!mediaRecorder.current) {
        reject(new Error('No active recorder'))
        return
      }
      mediaRecorder.current.onstop = () => {
        const blob = new Blob(audioChunks.current, { type: 'audio/webm' })
        isRecordingRef.current = false
        resolve(blob)
      }
      mediaRecorder.current.stop()
      mediaRecorder.current.stream.getTracks().forEach((t) => t.stop())
      setIsRecording(false)
    })
  }, [])

  return { isRecording, isRecordingRef, startRecording, stopRecording, error }
}