'use client'

import { MAX_TEXT_INPUT_LENGTH } from '@/app/constants'
import { Send } from 'lucide-react'

interface TextInputProps {
  value:        string
  placeholder:  string
  onChange:     (value: string) => void
  onSubmit:     () => void
  disabled?:    boolean
  variant?:     'hero' | 'chat'
}

export function TextInput({
  value, placeholder, onChange, onSubmit,
  disabled = false, variant = 'hero',
}: TextInputProps) {
  const isHero = variant === 'hero'

  return (
    <div className={`
      relative flex items-center w-full
      ${isHero
        ? 'bg-white/6 border border-white/12 hover:border-white/20 focus-within:border-orange-500/50 rounded-2xl shadow-[0_8px_32px_#00000040,inset_0_1px_0_#ffffff08]'
        : 'bg-white/4 border border-white/10 hover:border-white/16 focus-within:border-orange-500/40 rounded-2xl shadow-[0_4px_16px_#00000030]'
      }
      transition-all duration-200
    `}>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && !disabled && onSubmit()}
        placeholder={placeholder}
        maxLength={MAX_TEXT_INPUT_LENGTH}
        disabled={disabled}
        className={`
          flex-1 min-w-0 bg-transparent
          ${isHero ? 'px-5 py-4 text-base' : 'px-5 py-3.5 text-sm'}
          text-white/90 placeholder:text-white/25
          outline-none border-none ring-0
          focus:outline-none focus:border-none focus:ring-0
          disabled:opacity-40 disabled:cursor-not-allowed
        `}
      />

      <button
        onClick={onSubmit}
        disabled={!value.trim() || disabled}
        className={`
          flex-shrink-0 flex items-center justify-center
          mr-2 rounded-xl
          ${isHero ? 'w-10 h-10' : 'w-8 h-8'}
          bg-orange-500/20 hover:bg-orange-500/35
          border border-orange-500/30 hover:border-orange-500/60
          text-orange-400 hover:text-orange-300
          disabled:opacity-20 disabled:cursor-not-allowed
          transition-all duration-200
          shadow-[0_0_12px_#d87c2a20]
          hover:shadow-[0_0_20px_#d87c2a40]
          outline-none focus:outline-none
        `}
      >
        <Send className={isHero ? 'w-4 h-4' : 'w-3.5 h-3.5'} />
      </button>
    </div>
  )
}