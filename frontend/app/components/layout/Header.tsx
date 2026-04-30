/**
 * components/layout/Header.tsx
 * Responsive ARIA header with brand mark.
 */

'use client'

export function Header() {
  return (
    <header className="
      flex items-center gap-2 sm:gap-3
      px-4 sm:px-6 lg:px-8
      py-3 sm:py-4 lg:py-5
      border-b border-white/5
      backdrop-blur-sm
      sticky top-0 z-50
      bg-[#080810]/80
    ">
      {/* brand dot */}
      <div className="
        w-2 h-2 rounded-full flex-shrink-0
        bg-orange-500
        shadow-[0_0_8px_#f97316,0_0_20px_#f9731640]
        animate-pulse
      " />

      {/* brand name */}
      <span className="
        text-xs sm:text-sm font-semibold
        tracking-[0.2em] sm:tracking-widest
        text-white/80 uppercase
      ">
        ARIA
      </span>

      {/* tagline — hidden on very small screens */}
      <span className="
        ml-auto text-[10px] sm:text-xs
        text-white/20 hidden xs:block
        tracking-wide
      ">
        <span className="hidden sm:inline">Adaptive Reality Intelligence Architect</span>
        <span className="sm:hidden">AI App Builder</span>
      </span>
    </header>
  )
}