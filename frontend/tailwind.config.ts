import type { Config } from 'tailwindcss'

const config: Config = {
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {

      // ── Breakpoints ───────────────────────────────────────
      screens: {
        'xs': '480px',
      },

      // ── Brand fonts ───────────────────────────────────────
      fontFamily: {
        sans: ['var(--font-inter)', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },

      // ── Brand colors ──────────────────────────────────────
      colors: {
        brand: {
          orange:     '#D87C2A',
          'orange-l': '#F0A050',
          'orange-d': '#B86020',
          dark:       '#080810',
          'dark-2':   '#0F0F1A',
          'dark-3':   '#111118',
        },
      },

      // ── Custom animations ────────────────────────────────
      animation: {
        'pulse-slow':    'pulse 3s ease-in-out infinite',
        'pulse-glow':    'pulseGlow 2s ease-in-out infinite',
        'shimmer':       'shimmer 2s linear infinite',
        'fade-in':       'fadeIn 0.3s ease-out',
        'slide-up':      'slideUp 0.35s cubic-bezier(0.25, 0.46, 0.45, 0.94)',
        'spin-slow':     'spin 3s linear infinite',
        'bounce-gentle': 'bounceGentle 1.5s ease-in-out infinite',
        'glow-pulse':    'glowPulse 2s ease-in-out infinite',
      },

      // ── Keyframes ─────────────────────────────────────────
      keyframes: {
        pulseGlow: {
          '0%, 100%': {
            opacity: '0.6',
            transform: 'scale(1)',
          },
          '50%': {
            opacity: '1',
            transform: 'scale(1.08)',
          },
        },
        shimmer: {
          '0%':   { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        fadeIn: {
          '0%':   { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%':   { opacity: '0', transform: 'translateY(12px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        bounceGentle: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%':      { transform: 'translateY(-4px)' },
        },
        glowPulse: {
          '0%, 100%': { boxShadow: '0 0 12px #d87c2a30' },
          '50%':      { boxShadow: '0 0 28px #d87c2a60, 0 0 48px #d87c2a20' },
        },
      },

      // ── Box shadows ───────────────────────────────────────
      boxShadow: {
        'brand':      '0 0 20px #d87c2a30',
        'brand-lg':   '0 0 40px #d87c2a40, 0 0 80px #d87c2a10',
        'card':       '0 8px 32px #00000050, inset 0 1px 0 #ffffff06',
        'card-hover': '0 16px 48px #00000060, inset 0 1px 0 #ffffff10',
        'inner-top':  'inset 0 1px 0 #ffffff08',
        'glow-sm':    '0 0 12px #d87c2a25',
        'glow-md':    '0 0 24px #d87c2a35',
        'glow-lg':    '0 0 48px #d87c2a25',
      },

      // ── Background gradients ──────────────────────────────
      backgroundImage: {
        'brand-gradient':   'linear-gradient(135deg, #D87C2A, #F0A050)',
        'dark-gradient':    'linear-gradient(180deg, #0F0F1A, #080810)',
        'card-gradient':    'linear-gradient(180deg, rgba(255,255,255,0.04), rgba(255,255,255,0.01))',
        'shimmer-gradient': 'linear-gradient(90deg, transparent, rgba(255,255,255,0.04), transparent)',
      },

      // ── Border radius ─────────────────────────────────────
      borderRadius: {
        '4xl': '2rem',
        '5xl': '2.5rem',
      },

      // ── Backdrop blur ─────────────────────────────────────
      backdropBlur: {
        'xs': '2px',
      },

    },
  },
  plugins: [],
}

export default config