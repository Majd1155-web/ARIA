'use client'

import { useEffect, useRef } from 'react'
import { motion }            from 'framer-motion'
import ReactMarkdown         from 'react-markdown'
import { VARIANTS }          from '@/app/constants'
import type { Message }      from '@/app/types'

interface ConversationThreadProps {
  messages: Message[]
  isTyping?: boolean
}

export function ConversationThread({
  messages,
  isTyping = false
}: ConversationThreadProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div className="
      flex flex-col gap-5
      h-[46vh] lg:h-[50vh]
      overflow-y-auto
      scroll-smooth
    ">
      {messages.map((msg, i) => (
        <motion.div
          key={i}
          {...VARIANTS.slideUp}
          transition={{ delay: Math.min(i * 0.04, 0.2) }}
          className={`flex gap-3 items-start ${
            msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'
          }`}
        >
          {/* avatar */}
          <div className={`
            w-8 h-8 rounded-full flex-shrink-0
            flex items-center justify-center
            text-[10px] font-bold
            ${msg.role === 'aria'
              ? 'bg-gradient-to-b from-orange-500/40 to-orange-600/20 text-orange-300 border border-orange-500/30 shadow-[0_0_12px_#d87c2a30]'
              : 'bg-gradient-to-b from-white/15 to-white/5 text-white/70 border border-white/15'
            }
          `}>
            {msg.role === 'aria' ? 'A' : 'Y'}
          </div>

          {/* bubble — capped width, never touches edge */}
          <div className={`
            px-4 py-3 rounded-2xl
            text-sm leading-relaxed
            max-w-[65%]
            break-words word-break
            ${msg.role === 'aria'
              ? 'bg-gradient-to-b from-white/7 to-white/4 text-white/85 rounded-tl-sm border border-white/10 shadow-[0_4px_16px_#00000030]'
              : 'bg-gradient-to-b from-orange-500/25 to-orange-600/15 text-orange-50 rounded-tr-sm border border-orange-500/25 shadow-[0_4px_16px_#d87c2a15]'
            }
          `}>
            <ReactMarkdown
              components={{
                p:      ({ children }) => <p className="mb-1.5 last:mb-0">{children}</p>,
                strong: ({ children }) => <strong className="font-semibold text-white/95">{children}</strong>,
                em:     ({ children }) => <em className="italic text-white/80">{children}</em>,
                ul:     ({ children }) => <ul className="mt-1.5 mb-1 space-y-1 list-none pl-0">{children}</ul>,
                ol:     ({ children }) => <ol className="mt-1.5 mb-1 space-y-1 list-decimal list-inside">{children}</ol>,
                li:     ({ children }) => (
                  <li className="flex items-start gap-2">
                    <span className="mt-2 w-1 h-1 rounded-full bg-orange-400/60 flex-shrink-0" />
                    <span>{children}</span>
                  </li>
                ),
                code: ({ children }) => (
                  <code className="px-1.5 py-0.5 rounded bg-white/10 text-orange-300 text-xs font-mono">
                    {children}
                  </code>
                ),
              }}
            >
              {msg.content}
            </ReactMarkdown>
          </div>
        </motion.div>
      ))}
      {/* ARIA typing indicator */}
      {isTyping && (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex gap-3 items-start"
        >
          <div className="
            w-8 h-8 rounded-full flex-shrink-0
            flex items-center justify-center
            text-[10px] font-bold
            bg-gradient-to-b from-orange-500/40 to-orange-600/20
            text-orange-300 border border-orange-500/30
            shadow-[0_0_12px_#d87c2a30]
          ">
            A
          </div>
          <div className="
            px-4 py-3 rounded-2xl rounded-tl-sm
            bg-gradient-to-b from-white/7 to-white/4
            border border-white/10
          ">
            <div className="flex gap-1.5 items-center h-4">
              {[0, 1, 2].map((i) => (
                <motion.div
                  key={i}
                  className="w-1.5 h-1.5 rounded-full bg-orange-400/60"
                  animate={{ opacity: [0.3, 1, 0.3], scale: [0.8, 1.2, 0.8] }}
                  transition={{
                    duration: 1,
                    repeat: Infinity,
                    delay: i * 0.2
                  }}
                />
              ))}
            </div>
          </div>
        </motion.div>
      )}
      <div ref={bottomRef} />
    </div>
  )
}