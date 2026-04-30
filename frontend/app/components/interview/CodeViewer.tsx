/**
 * components/interview/CodeViewer.tsx
 * Generated code viewer with tabs — responsive.
 */

'use client'

import { useState } from 'react'
import { Code2 }    from 'lucide-react'
import type { GeneratedFile } from '@/app/types'

interface CodeViewerProps {
  files: GeneratedFile[]
}

export function CodeViewer({ files }: CodeViewerProps) {
  const [activeTab, setActiveTab] = useState(0)
  if (!files.length) return null

  return (
    <div className="
      bg-gradient-to-b from-white/4 to-white/2
      border border-white/8 rounded-2xl overflow-hidden
    ">
      {/* tabs */}
      <div className="
        flex border-b border-white/8
        overflow-x-auto scrollbar-none
        bg-white/2
      ">
        {files.map((f, i) => (
          <button
            key={i}
            onClick={() => setActiveTab(i)}
            className={`
              px-3 sm:px-4 py-2.5 sm:py-3
              text-[10px] sm:text-xs font-mono
              flex items-center gap-1.5 sm:gap-2
              whitespace-nowrap flex-shrink-0
              border-b-2 transition-all duration-200
              ${activeTab === i
                ? 'text-orange-400 border-orange-400 bg-orange-500/5'
                : 'text-white/30 border-transparent hover:text-white/50'
              }
            `}
          >
            <Code2 className="w-2.5 h-2.5 sm:w-3 sm:h-3 flex-shrink-0" />
            {f.path}
          </button>
        ))}
      </div>

      {/* code */}
      <div className="max-h-56 sm:max-h-72 lg:max-h-80 overflow-auto p-3 sm:p-4">
        <pre className="
          text-[10px] sm:text-xs text-white/60
          font-mono leading-relaxed whitespace-pre-wrap
          break-words
        ">
          {files[activeTab]?.content}
        </pre>
      </div>
    </div>
  )
}