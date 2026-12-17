import colors from 'tailwindcss/colors'

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        /* ── Clean Light Workspace Palette ── */
        bg:      '#f8fafc',   /* crisp slate-50 canvas */
        surface: '#ffffff',   /* pure white card surface */
        s2:      '#f1f5f9',   /* subtle recessed surface */
        s3:      '#e2e8f0',   /* hover / subtle fill */
        b1:      '#e2e8f0',   /* default hairline border */
        b2:      '#cbd5e1',   /* hover / emphasized border */
        accent:  '#059669',   /* refined emerald primary */
        emerald: { ...colors.emerald, DEFAULT: '#047857' },
        violet:  { ...colors.violet,  DEFAULT: '#7c3aed' },
        amber:   { ...colors.amber,   DEFAULT: '#d97706' },
        rose:    { ...colors.rose,    DEFAULT: '#e11d48' },
        success: '#16a34a',   /* positive / connected green */
        t1:      '#0f172a',   /* high-contrast primary ink */
        t2:      '#334155',   /* clear secondary body ink */
        t3:      '#64748b',   /* readable muted metadata ink */
      },
      keyframes: {
        fadeUp:   { from: { opacity: 0, transform: 'translateY(8px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        slideIn:  { from: { transform: 'translateY(-8px) scale(.98)', opacity: 0 }, to: { transform: 'translateY(0) scale(1)', opacity: 1 } },
        pulse2:   { '0%,100%': { opacity: .45 }, '50%': { opacity: 1 } },
        spin:     { to: { transform: 'rotate(360deg)' } },
        shimmer:  { from: { backgroundPosition: '-200% 0' }, to: { backgroundPosition: '200% 0' } },
      },
      animation: {
        fadeUp:  'fadeUp .24s cubic-bezier(.22,1,.36,1) both',
        slideIn: 'slideIn .2s cubic-bezier(.22,1,.36,1) both',
        pulse2:  'pulse2 2.2s ease-in-out infinite',
        spin:    'spin 1s linear infinite',
        shimmer: 'shimmer 1.6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
