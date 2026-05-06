/**
 * components/apps/AppsPanel.tsx
 * ─────────────────────────────
 * Slide-in panel that shows all previously generated apps.
 *
 * Behaviour:
 *   - Opens when the user clicks "My Apps" in the header
 *   - Fetches the app list from GET /apps on first open
 *   - Each card shows app name, description, language flag, date, file count
 *   - "Open" button loads the full app into the Done screen
 *   - "Delete" button soft-deletes with confirmation
 *   - Loading, empty, and error states are all handled
 */

'use client'

import { useEffect, useCallback }   from 'react'
import { motion, AnimatePresence }  from 'framer-motion'
import { X, Download, Trash2, ExternalLink, Clock, FileCode } from 'lucide-react'

import { useARIAStore }          from '@/app/store/aria'
import { listApps, getApp, deleteApp } from '@/app/services/api'
import { ARIA_LANGUAGES }        from '@/app/constants'
import type { AppSummary, StoredApp } from '@/app/types'

interface AppsPanelProps {
  /** Called when the user opens an app — parent switches to Done stage */
  onOpenApp: (app: StoredApp) => void
  /** Called when the panel should close */
  onClose:   () => void
}

export function AppsPanel({ onOpenApp, onClose }: AppsPanelProps) {
  const {
    savedApps, appsLoading, appsError,
    setSavedApps, setAppsLoading, setAppsError, removeApp,
  } = useARIAStore()

  // ── fetch apps on mount ───────────────────────────────────
  const fetchApps = useCallback(async () => {
    setAppsLoading(true)
    setAppsError(null)
    try {
      const res = await listApps(50)
      setSavedApps(res.apps)
    } catch (e) {
      setAppsError(
        e instanceof Error ? e.message : 'Could not load apps.'
      )
    } finally {
      setAppsLoading(false)
    }
  }, [setSavedApps, setAppsLoading, setAppsError])

  useEffect(() => {
    fetchApps()
  }, [fetchApps])

  // ── open a stored app ─────────────────────────────────────
  // Fetches the full app (with files) then hands it to the parent
  // which switches the pipeline stage to 'done'.
  const handleOpen = useCallback(async (appId: string) => {
    try {
      const app = await getApp(appId)
      onOpenApp(app)
    } catch (e) {
      setAppsError(
        e instanceof Error ? e.message : 'Could not load app.'
      )
    }
  }, [onOpenApp, setAppsError])

  // ── delete an app ─────────────────────────────────────────
  const handleDelete = useCallback(async (appId: string, appName: string) => {
    if (!confirm(`Delete "${appName}"? This cannot be undone.`)) return
    try {
      await deleteApp(appId)
      removeApp(appId)
    } catch (e) {
      setAppsError(
        e instanceof Error ? e.message : 'Could not delete app.'
      )
    }
  }, [removeApp, setAppsError])

  // ── helpers ───────────────────────────────────────────────
  function getFlag(langCode: string): string {
    return ARIA_LANGUAGES.find(l => l.code === langCode)?.flag ?? '🌐'
  }

  function formatDate(iso: string | null): string {
    if (!iso) return '—'
    return new Date(iso).toLocaleDateString(undefined, {
      month: 'short', day: 'numeric', year: 'numeric',
    })
  }

  // ── render ────────────────────────────────────────────────
  return (
    <>
      {/* backdrop — click outside to close */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{    opacity: 0 }}
        transition={{ duration: 0.2 }}
        className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40"
        onClick={onClose}
      />

      {/* panel — slides in from the right */}
      <motion.aside
        initial={{ x: '100%' }}
        animate={{ x: 0 }}
        exit={{    x: '100%' }}
        transition={{ type: 'spring', damping: 28, stiffness: 260 }}
        className="
          fixed top-0 right-0 bottom-0 z-50
          w-full sm:w-[420px] lg:w-[480px]
          bg-[#0e0e1a] border-l border-white/8
          flex flex-col
          overflow-hidden
        "
      >
        {/* ── header ──────────────────────────────────────── */}
        <div className="
          flex items-center justify-between
          px-5 py-4
          border-b border-white/8
          flex-shrink-0
        ">
          <div>
            <h2 className="text-white/90 font-semibold text-base">My Apps</h2>
            {!appsLoading && !appsError && (
              <p className="text-white/30 text-xs mt-0.5">
                {savedApps.length === 0
                  ? 'No apps yet'
                  : `${savedApps.length} app${savedApps.length === 1 ? '' : 's'} generated`}
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            className="
              p-2 rounded-lg
              text-white/40 hover:text-white/80
              hover:bg-white/8
              transition-colors duration-150
            "
            aria-label="Close panel"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* ── content ─────────────────────────────────────── */}
        <div className="flex-1 overflow-y-auto overscroll-contain">

          {/* loading state */}
          {appsLoading && (
            <div className="flex flex-col items-center justify-center h-48 gap-3">
              <div className="
                w-6 h-6 rounded-full
                border-2 border-white/10 border-t-orange-400
                animate-spin
              " />
              <p className="text-white/30 text-sm">Loading your apps…</p>
            </div>
          )}

          {/* error state */}
          {!appsLoading && appsError && (
            <div className="p-5">
              <div className="
                bg-red-500/10 border border-red-500/20
                rounded-xl p-4
                flex flex-col gap-3
              ">
                <p className="text-red-400 text-sm">{appsError}</p>
                <button
                  onClick={fetchApps}
                  className="
                    self-start text-xs text-white/50
                    hover:text-white/80 underline
                    transition-colors duration-150
                  "
                >
                  Try again
                </button>
              </div>
            </div>
          )}

          {/* empty state */}
          {!appsLoading && !appsError && savedApps.length === 0 && (
            <div className="
              flex flex-col items-center justify-center
              h-64 px-8 text-center gap-3
            ">
              <div className="
                w-12 h-12 rounded-2xl
                bg-white/5 border border-white/10
                flex items-center justify-center
                text-2xl
              ">
                📦
              </div>
              <p className="text-white/50 text-sm font-medium">No apps yet</p>
              <p className="text-white/25 text-xs leading-relaxed">
                Apps you build with ARIA will appear here so you can download them again anytime.
              </p>
            </div>
          )}

          {/* app cards */}
          {!appsLoading && !appsError && savedApps.length > 0 && (
            <ul className="p-4 flex flex-col gap-3">
              {savedApps.map((app) => (
                <AppCard
                  key={app.app_id}
                  app={app}
                  onOpen={handleOpen}
                  onDelete={handleDelete}
                  getFlag={getFlag}
                  formatDate={formatDate}
                />
              ))}
            </ul>
          )}
        </div>
      </motion.aside>
    </>
  )
}


// ── APP CARD ─────────────────────────────────────────────────

interface AppCardProps {
  app:        AppSummary
  onOpen:     (appId: string) => void
  onDelete:   (appId: string, appName: string) => void
  getFlag:    (lang: string) => string
  formatDate: (iso: string | null) => string
}

function AppCard({ app, onOpen, onDelete, getFlag, formatDate }: AppCardProps) {
  return (
    <li className="
      bg-white/3 border border-white/8
      rounded-xl p-4
      hover:bg-white/5 hover:border-white/14
      transition-all duration-150
      group
    ">
      {/* top row — name + flag */}
      <div className="flex items-start justify-between gap-3 mb-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-lg leading-none flex-shrink-0">
            {getFlag(app.language)}
          </span>
          <h3 className="
            text-white/90 font-semibold text-sm
            truncate
          ">
            {app.app_name}
          </h3>
        </div>

        {/* delete button — appears on hover */}
        <button
          onClick={() => onDelete(app.app_id, app.app_name)}
          className="
            flex-shrink-0 p-1.5 rounded-lg
            text-white/20 hover:text-red-400
            hover:bg-red-500/10
            opacity-0 group-hover:opacity-100
            transition-all duration-150
          "
          aria-label={`Delete ${app.app_name}`}
          title="Delete app"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* description */}
      <p className="
        text-white/40 text-xs leading-relaxed
        line-clamp-2 mb-3
      ">
        {app.description}
      </p>

      {/* meta row — date + file count */}
      <div className="flex items-center gap-3 mb-4">
        <span className="flex items-center gap-1 text-white/25 text-xs">
          <Clock className="w-3 h-3" />
          {formatDate(app.created_at)}
        </span>
        <span className="flex items-center gap-1 text-white/25 text-xs">
          <FileCode className="w-3 h-3" />
          {app.file_count} file{app.file_count === 1 ? '' : 's'}
        </span>
        {app.version > 1 && (
          <span className="text-white/20 text-xs">v{app.version}</span>
        )}
      </div>

      {/* open button */}
      <button
        onClick={() => onOpen(app.app_id)}
        className="
          w-full flex items-center justify-center gap-2
          py-2 rounded-lg
          bg-orange-500/10 hover:bg-orange-500/20
          border border-orange-500/20 hover:border-orange-500/40
          text-orange-400 hover:text-orange-300
          text-xs font-medium
          transition-all duration-150
        "
      >
        <ExternalLink className="w-3.5 h-3.5" />
        Open App
      </button>
    </li>
  )
}