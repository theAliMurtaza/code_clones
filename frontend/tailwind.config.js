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
        bg:      '#020617',   /* app canvas */
        surface: '#0e1525',   /* primary surface */
        s2:      '#151f31',   /* raised surface */
        s3:      '#1c2940',   /* hover / subtle fill */
        b1:      '#293852',   /* border default */
        b2:      '#415473',   /* border hover */
        accent:  '#22c55e',   /* endpoint-green primary action */
        emerald: '#34d399',   /* positive state */
        violet:  '#a78bfa',   /* purple */
        amber:   '#f59e0b',   /* orange/amber */
        rose:    '#f43f5e',   /* red/rose */
        success: '#22c55e',   /* success green */
        t1:      '#f8fafc',   /* primary text — near white */
        t2:      '#bac7db',   /* secondary text */
        t3:      '#91a2bd',   /* muted text */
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
