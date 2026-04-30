/**
 * app/layout.tsx
 * Root layout — wraps every page with fonts, metadata, and providers.
 */

import type { Metadata, Viewport } from 'next'
import { Inter } from 'next/font/google'
import { TooltipProvider } from '@/components/ui/tooltip'
import './globals.css'

const inter = Inter({
  subsets:  ['latin'],
  variable: '--font-inter',
  display:  'swap',
})

export const metadata: Metadata = {
  title:       'ARIA — Adaptive Reality Intelligence Architect',
  description: 'Describe your app. We build it. It grows with you.',
  keywords:    ['AI', 'app builder', 'no-code', 'voice', 'ARIA'],
  authors:     [{ name: 'ARIA' }],
  robots:      'index, follow',
  openGraph: {
    title:       'ARIA — Build apps with your voice',
    description: 'Describe your app. We build it. It grows with you.',
    type:        'website',
  },
}

export const viewport: Viewport = {
  width:        'device-width',
  initialScale: 1,
  maximumScale: 1,
  themeColor:   '#080810',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans antialiased">
        <TooltipProvider delayDuration={300}>
          {children}
        </TooltipProvider>
      </body>
    </html>
  )
}