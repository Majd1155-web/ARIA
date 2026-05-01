/**
 * app/hooks/useMicrophone.ts
 * --------------------------
 * Microphone recording hook with:
 * - Proper permission error handling
 * - Automatic cleanup on unmount
 * - Recording timeout protection
 * - Ref-based state to avoid stale closures
 */

import { useRef, useState, useCallback, useEffect } from 'react'

// max recording duration in milliseconds — 2 minutes
const MAX_RECORDING_MS = 120_000

export type MicError =
  | 'permission_denied'
  | 'not_supported'
  | 'recording_too_long'
  | 'unknown'

export interface MicrophoneState {
  isRecording:    boolean
  isRecordingRef: React.MutableRefObject<boolean>
  error:          MicError | null
  errorMessage:   string | null
  startRecording: () => Promise<void>
  stopRecording:  () => Promise<Blob>
  clearError:     () => void
}

export function useMicrophone(): MicrophoneState {
  const mediaRecorder  = useRef<MediaRecorder | null>(null)
  const audioChunks    = useRef<Blob[]>([])
  const isRecordingRef = useRef(false)
  const timeoutRef     = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [isRecording, setIsRecording] = useState(false)
  const [error,       setError]       = useState<MicError | null>(null)
  const [errorMessage,setErrorMessage]= useState<string | null>(null)

  // cleanup on unmount
  useEffect(() => {
    return () => {
      // stop any active recording when component unmounts
      if (mediaRecorder.current &&
          mediaRecorder.current.state !== 'inactive') {
        mediaRecorder.current.stop()
        mediaRecorder.current.stream
          .getTracks()
          .forEach((t) => t.stop())
      }
      // clear timeout
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current)
      }
    }
  }, [])

  const clearError = useCallback(() => {
    setError(null)
    setErrorMessage(null)
  }, [])

  const startRecording = useCallback(async () => {
    clearError()

    // check browser support
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError('not_supported')
      setErrorMessage('Your browser does not support audio recording. Please use Chrome or Firefox.')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          sampleRate:       16000,
        }
      })

      mediaRecorder.current = new MediaRecorder(stream)
      audioChunks.current   = []

      mediaRecorder.current.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.current.push(e.data)
      }

      mediaRecorder.current.start()
      isRecordingRef.current = true
      setIsRecording(true)

      // auto-stop after max duration
      timeoutRef.current = setTimeout(() => {
        if (isRecordingRef.current) {
          setError('recording_too_long')
          setErrorMessage('Recording stopped — maximum duration reached.')
          mediaRecorder.current?.stop()
          mediaRecorder.current?.stream.getTracks().forEach((t) => t.stop())
          isRecordingRef.current = false
          setIsRecording(false)
        }
      }, MAX_RECORDING_MS)

    } catch (err) {
      if (err instanceof Error) {
        if (err.name === 'NotAllowedError' ||
            err.name === 'PermissionDeniedError') {
          setError('permission_denied')
          setErrorMessage(
            'Microphone access denied. Please allow microphone access in your browser settings.'
          )
        } else if (err.name === 'NotFoundError') {
          setError('not_supported')
          setErrorMessage('No microphone found. Please connect a microphone and try again.')
        } else {
          setError('unknown')
          setErrorMessage('Could not access microphone. Please try again.')
        }
      }
    }
  }, [clearError])

  const stopRecording = useCallback((): Promise<Blob> => {
    return new Promise((resolve, reject) => {
      // clear the timeout
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current)
        timeoutRef.current = null
      }

      if (!mediaRecorder.current) {
        reject(new Error('No active recorder'))
        return
      }

      mediaRecorder.current.onstop = () => {
        const blob = new Blob(audioChunks.current, { type: 'audio/webm' })
        isRecordingRef.current = false
        resolve(blob)
      }

      try {
        mediaRecorder.current.stop()
        mediaRecorder.current.stream.getTracks().forEach((t) => t.stop())
        setIsRecording(false)
      } catch (e) {
        reject(e)
      }
    })
  }, [])

  return {
    isRecording,
    isRecordingRef,
    error,
    errorMessage,
    startRecording,
    stopRecording,
    clearError,
  }
}