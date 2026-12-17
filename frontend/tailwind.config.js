/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['DM Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      colors: {
        /* ── Dark Theme Palette ── */
        bg:      '#f6f4ee',   /* warm app canvas */
        surface: '#ffffff',   /* primary surface */
        s2:      '#f7f7f4',   /* raised surface */
        s3:      '#edf0eb',   /* hover / subtle fill */
        b1:      '#e1dfd5',   /* border default */
        b2:      '#c7c4b8',   /* border hover */
        accent:  '#198754',   /* workspace-green primary action */
        emerald: '#15803d',   /* positive state */
        violet:  '#a78bfa',   /* purple */
        amber:   '#f59e0b',   /* orange/amber */
        rose:    '#f43f5e',   /* red/rose */
        success: '#22c55e',   /* success green */
        t1:      '#142033',   /* primary text */
        t2:      '#46556a',   /* secondary text */
        t3:      '#718096',   /* muted text */
      },
      keyframes: {
        fadeUp:  { from: { opacity: 0, transform: 'translateY(10px)' }, to: { opacity: 1, transform: 'translateY(0)' } },
        slideIn: { from: { transform: 'translateX(110%)', opacity: 0 }, to: { transform: 'translateX(0)', opacity: 1 } },
        pulse2:  { '0%,100%': { opacity: .4 }, '50%': { opacity: 1 } },
        spin:    { to: { transform: 'rotate(360deg)' } },
        shimmer: { from: { backgroundPosition: '-200% 0' }, to: { backgroundPosition: '200% 0' } },
      },
      animation: {
        fadeUp:  'fadeUp .3s cubic-bezier(.22,1,.36,1) both',
        slideIn: 'slideIn .3s ease both',
        pulse2:  'pulse2 2.2s ease infinite',
        spin:    'spin 1s linear infinite',
        shimmer: 'shimmer 2s linear infinite',
      },
    },
  },
  plugins: [],
}
