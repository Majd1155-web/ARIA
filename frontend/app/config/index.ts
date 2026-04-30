/**
 * app/config/index.ts
 * -------------------
 * Frontend application configuration.
 * Reads from environment variables with safe defaults.
 */

export const config = {
  /** ARIA backend API base URL */
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000',

  /** App name shown in UI */
  appName: 'ARIA',

  /** App full name */
  appFullName: 'Adaptive Reality Intelligence Architect',

  /** Current environment */
  isDev: process.env.NODE_ENV === 'development',
  isProd: process.env.NODE_ENV === 'production',
} as const