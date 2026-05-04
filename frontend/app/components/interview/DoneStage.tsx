/**
 * components/interview/DoneStage.tsx
 * Success screen — spec summary, code viewer, ZIP download.
 */

'use client'

import { useState }              from 'react'
import { motion }                from 'framer-motion'
import { Download, Sparkles, CheckCircle2 } from 'lucide-react'
import { COPY, VARIANTS }        from '@/app/constants'
import { CodeViewer }            from './CodeViewer'
import type { AppSpec, GeneratedFile } from '@/app/types'

interface DoneStageProps {
  spec:           AppSpec
  generatedFiles: GeneratedFile[]
  onDownload:     () => void
  onReset:        () => void
}

export function DoneStage({ spec, generatedFiles, onDownload, onReset }: DoneStageProps) {
  const [isDownloading, setIsDownloading] = useState(false)

  // ── ZIP download ─────────────────────────────────────────
  // Dynamically imports JSZip so it doesn't bloat the initial bundle.
  // Builds the correct folder structure then triggers browser download.
  async function handleDownload() {
    setIsDownloading(true)
    try {
      const JSZip    = (await import('jszip')).default
      const zip      = new JSZip()
      const appSlug  = spec.app_name.toLowerCase().replace(/\s+/g, '-')

      // add every generated file at its correct path inside the ZIP
      for (const file of generatedFiles) {
        zip.file(file.path, file.content)
      }

      // generate ZIP blob and trigger download
      const blob = await zip.generateAsync({ type: 'blob' })
      const url  = URL.createObjectURL(blob)
      const a    = document.createElement('a')
      a.href     = url
      a.download = `${appSlug}.zip`
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      console.error('ZIP download failed:', e)
      // fall back to the parent's per-file download if ZIP fails
      onDownload()
    } finally {
      setIsDownloading(false)
    }
  }

  return (
    <motion.div
      key="done"
      {...VARIANTS.fadeInUp}
      className="flex flex-col gap-3 sm:gap-4 lg:gap-5 w-full"
    >
      {/* success banner */}
      <div className="
        flex items-center gap-3
        bg-gradient-to-r from-green-500/10 to-emerald-500/5
        border border-green-500/20 rounded-2xl
        px-4 sm:px-5 py-3 sm:py-4
      ">
        <CheckCircle2 className="w-4 h-4 sm:w-5 sm:h-5 text-green-400 flex-shrink-0" />
        <div className="min-w-0">
          <p className="text-green-400 font-medium text-sm sm:text-base truncate">
            {COPY.APP_READY(spec.app_name)}
          </p>
          <p className="text-white/30 text-xs mt-0.5">
            {COPY.FILES_GENERATED(generatedFiles.length)}
          </p>
        </div>

        {/* download button */}
        <button
          onClick={handleDownload}
          disabled={isDownloading}
          className="
            ml-auto flex-shrink-0
            flex items-center gap-1.5 sm:gap-2
            bg-white/5 hover:bg-white/10
            border border-white/10 hover:border-white/20
            rounded-xl px-3 sm:px-4 py-1.5 sm:py-2
            text-xs sm:text-sm text-white/70 hover:text-white/90
            transition-all duration-200
            disabled:opacity-50 disabled:cursor-not-allowed
          "
        >
          <Download className={`w-3 h-3 sm:w-4 sm:h-4 ${isDownloading ? 'animate-bounce' : ''}`} />
          <span className="hidden xs:inline">
            {isDownloading ? 'Zipping...' : COPY.DOWNLOAD_ALL}
          </span>
        </button>
      </div>

      {/* spec summary — responsive grid */}
      <div className="grid grid-cols-1 xs:grid-cols-2 gap-2 sm:gap-3">
        {/* features */}
        <div className="bg-white/3 border border-white/8 rounded-xl p-3 sm:p-4">
          <p className="text-[10px] sm:text-xs text-white/30 uppercase tracking-wider mb-2 sm:mb-3">
            {COPY.FEATURES_LABEL}
          </p>
          <ul className="flex flex-col gap-1 sm:gap-1.5">
            {spec.features.slice(0, 4).map((f, i) => (
              <li key={i} className="text-xs sm:text-sm text-white/60 flex items-center gap-1.5 sm:gap-2">
                <span className="w-1 h-1 rounded-full bg-orange-400/60 flex-shrink-0" />
                <span className="truncate">{f}</span>
              </li>
            ))}
          </ul>
        </div>

        {/* pages */}
        <div className="bg-white/3 border border-white/8 rounded-xl p-3 sm:p-4">
          <p className="text-[10px] sm:text-xs text-white/30 uppercase tracking-wider mb-2 sm:mb-3">
            {COPY.PAGES_LABEL}
          </p>
          <ul className="flex flex-col gap-1 sm:gap-1.5">
            {spec.pages.slice(0, 4).map((p, i) => (
              <li key={i} className="text-xs sm:text-sm text-white/60 flex items-center gap-1.5 sm:gap-2">
                <span className="w-1 h-1 rounded-full bg-orange-400/60 flex-shrink-0" />
                <span className="truncate">{p.name}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* code viewer */}
      <CodeViewer files={generatedFiles} />

      {/* reset */}
      <button
        onClick={onReset}
        className="
          flex items-center justify-center gap-2
          w-full py-2.5 sm:py-3
          border border-white/10 hover:border-white/20
          rounded-xl text-xs sm:text-sm
          text-white/40 hover:text-white/70
          hover:bg-white/3
          transition-all duration-200
        "
      >
        <Sparkles className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
        {COPY.BUILD_ANOTHER}
      </button>
    </motion.div>
  )
}