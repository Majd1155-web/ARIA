/**
 * app/hooks/useMicrophone.ts
 * --------------------------
 * Production-grade microphone recording hook.
 *
 * Audio quality optimizations:
 * - Maximum sample rate (48kHz) for highest fidelity input
 * - Echo cancellation to remove speaker feedback
 * - Noise suppression to filter background noise
 * - Auto gain control to normalize volume levels
 * - Channel count forced to mono — Whisper is trained on mono audio,
 *   stereo wastes bandwidth and can confuse language detection
 * - timeslice on MediaRecorder.start() collects chunks every 250ms
 *   instead of one giant chunk at the end — reduces data loss risk
 * - Best available codec selected automatically per browser
 *
 * Reliability:
 * - Ref-based recording state to avoid stale closures
 * - Automatic cleanup on component unmount
 * - 2-minute timeout protection
 * - Typed error states with human-readable messages
 */

import { useRef, useState, useCallback, useEffect } from 'react'

// max recording duration — 2 minutes
const MAX_RECORDING_MS = 120_000

// chunk interval — collect audio data every 250ms
// prevents data loss if stop() fires before final chunk
const CHUNK_INTERVAL_MS = 250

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

/**
 * Returns the best supported MIME type for audio recording.
 * Priority: webm/opus > webm > ogg/opus > mp4 > default
 * opus codec gives the best quality/size ratio for speech.
 */
function getBestMimeType(): string {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  for (const type of candidates) {
    if (MediaRecorder.isTypeSupported(type)) {
      return type
    }
  }
  return '' // let the browser decide
}

/**
 * Builds the best possible audio constraints for speech recognition.
 *
 * Key decisions:
 * - sampleRate 48000: highest quality, Whisper downsamples internally
 * - channelCount 1: mono — Whisper is trained on mono, stereo wastes bytes
 * - echoCancellation: removes echo from speakers bleeding into mic
 * - noiseSuppression: filters keyboard clicks, AC hum, background noise
 * - autoGainControl: normalizes volume — critical for accented speakers
 *   who may speak more quietly or have variable volume
 */
function getAudioConstraints(): MediaTrackConstraints {
  return {
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl:  true,
    sampleRate:       48000,
    channelCount:     1,
  }
}

export function useMicrophone(): MicrophoneState {
  const mediaRecorder  = useRef<MediaRecorder | null>(null)
  const audioChunks    = useRef<Blob[]>([])
  const isRecordingRef = useRef(false)
  const timeoutRef     = useRef<ReturnType<typeof setTimeout> | null>(null)
  const mimeTypeRef    = useRef<string>('')

  const [isRecording,  setIsRecording]  = useState(false)
  const [error,        setError]        = useState<MicError | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // cleanup on unmount — stop mic and clear timeout
  useEffect(() => {
    return () => {
      if (
        mediaRecorder.current &&
        mediaRecorder.current.state !== 'inactive'
      ) {
        mediaRecorder.current.stop()
        mediaRecorder.current.stream
          .getTracks()
          .forEach((t) => t.stop())
      }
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
    if (
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setError('not_supported')
      setErrorMessage(
        'Your browser does not support audio recording. ' +
        'Please use Chrome or Firefox.'
      )
      return
    }

    try {
      // request microphone with best quality constraints
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: getAudioConstraints(),
      })

      // log actual constraints the browser granted
// log actual constraints the browser granted
      const track = stream.getAudioTracks()[0]
      if (track) {
        const settings = track.getSettings()
        console.log(
          `[mic] Track: ${track.label} | ` +
          `sampleRate=${settings.sampleRate} | ` +
          `channels=${settings.channelCount} | ` +
          `noise=${settings.noiseSuppression} | ` +
          `echo=${settings.echoCancellation} | ` +
          `gain=${settings.autoGainControl}`
        )
      }

      // pick best codec
      const mimeType        = getBestMimeType()
      mimeTypeRef.current   = mimeType
      audioChunks.current   = []

      const recorderOptions = mimeType ? { mimeType } : {}
      mediaRecorder.current = new MediaRecorder(stream, recorderOptions)

      console.log(`[mic] Codec: ${mediaRecorder.current.mimeType}`)

      // collect chunks every 250ms — more reliable than single end chunk
      mediaRecorder.current.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.current.push(e.data)
      }

      // start with timeslice for chunked collection
      mediaRecorder.current.start(CHUNK_INTERVAL_MS)
      isRecordingRef.current = true
      setIsRecording(true)

      // auto-stop after max duration
      timeoutRef.current = setTimeout(() => {
        if (isRecordingRef.current) {
          console.warn('[mic] Max duration reached — auto-stopping')
          setError('recording_too_long')
          setErrorMessage('Recording stopped — maximum duration reached.')
          mediaRecorder.current?.stop()
          mediaRecorder.current?.stream
            .getTracks()
            .forEach((t) => t.stop())
          isRecordingRef.current = false
          setIsRecording(false)
        }
      }, MAX_RECORDING_MS)

    } catch (err) {
      if (err instanceof Error) {
        console.error(`[mic] Error: ${err.name} — ${err.message}`)

        if (
          err.name === 'NotAllowedError' ||
          err.name === 'PermissionDeniedError'
        ) {
          setError('permission_denied')
          setErrorMessage(
            'Microphone access denied. ' +
            'Please allow microphone access in your browser settings.'
          )
        } else if (err.name === 'NotFoundError') {
          setError('not_supported')
          setErrorMessage(
            'No microphone found. ' +
            'Please connect a microphone and try again.'
          )
        } else if (err.name === 'OverconstrainedError') {
          // browser rejected our constraints — retry with basic settings
          console.warn('[mic] Constraints rejected — retrying with basic settings')
          try {
            const stream = await navigator.mediaDevices.getUserMedia({
              audio: {
                echoCancellation: true,
                noiseSuppression: true,
              }
            })
            audioChunks.current   = []
            mediaRecorder.current = new MediaRecorder(stream)

            mediaRecorder.current.ondataavailable = (e) => {
              if (e.data.size > 0) audioChunks.current.push(e.data)
            }

            mediaRecorder.current.start(CHUNK_INTERVAL_MS)
            isRecordingRef.current = true
            setIsRecording(true)

          } catch {
            setError('unknown')
            setErrorMessage('Could not access microphone. Please try again.')
          }
        } else {
          setError('unknown')
          setErrorMessage('Could not access microphone. Please try again.')
        }
      }
    }
  }, [clearError])

  const stopRecording = useCallback((): Promise<Blob> => {
    return new Promise((resolve, reject) => {
      // clear the auto-stop timeout
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current)
        timeoutRef.current = null
      }

      if (!mediaRecorder.current) {
        reject(new Error('No active recorder'))
        return
      }

      mediaRecorder.current.onstop = () => {
        // use the mime type we recorded with for the blob
        const mimeType = mimeTypeRef.current || 'audio/webm'
        const blob     = new Blob(audioChunks.current, { type: mimeType })

        console.log(
          `[mic] Recording complete | ` +
          `chunks=${audioChunks.current.length} | ` +
          `size=${blob.size.toLocaleString()} bytes | ` +
          `type=${blob.type}`
        )

        isRecordingRef.current = false
        resolve(blob)
      }

      try {
        mediaRecorder.current.stop()
        mediaRecorder.current.stream
          .getTracks()
          .forEach((t) => t.stop())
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