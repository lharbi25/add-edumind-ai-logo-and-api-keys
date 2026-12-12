/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{html,ts}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Instrument Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['"Bricolage Grotesque"', '"Instrument Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      colors: {
        // Petrol "fountain-pen ink" — the primary brand colour.
        brand: {
          50: '#eaf5f4',
          100: '#cfe8e6',
          200: '#a2d2cd',
          300: '#6db5ae',
          400: '#3d958d',
          500: '#1f7a73',
          600: '#12635d',
          700: '#0f504c',
          800: '#0e403d',
          900: '#0c3533',
          950: '#06201f',
        },
        // Graphite neutrals with a faint green cast to sit with the ink.
        ink: {
          50: '#f6f7f5',
          100: '#eceeeb',
          200: '#dadfda',
          300: '#b9c1bb',
          400: '#88928b',
          500: '#636d66',
          600: '#4a534d',
          700: '#39413c',
          800: '#252b27',
          900: '#151a17',
        },
        mint: {
          50: '#ecf8ee',
          100: '#d3f0d8',
          400: '#5cc277',
          500: '#33a653',
          600: '#258842',
          700: '#1f6c37',
        },
        // Highlighter yellow — the signature accent.
        marker: {
          100: '#fff6cc',
          200: '#ffec99',
          300: '#ffe066',
          400: '#ffd43b',
          500: '#f5c400',
        },
      },
      borderRadius: {
        '2xl': '0.875rem',
        '3xl': '1.25rem',
      },
      boxShadow: {
        soft: '0 1px 0 rgba(21, 26, 23, 0.04), 0 1px 2px rgba(21, 26, 23, 0.06)',
        card: '0 1px 0 rgba(21, 26, 23, 0.05), 4px 4px 0 -1px #dadfda, 4px 4px 0 0 #b9c1bb',
        glow: '0 10px 30px -12px rgba(18, 99, 93, 0.55)',
        sidebar: 'none',
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'scale-in': {
          '0%': { opacity: '0', transform: 'scale(0.97)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 0.4s ease-out both',
        'fade-up': 'fade-up 0.5s cubic-bezier(0.16, 1, 0.3, 1) both',
        'scale-in': 'scale-in 0.25s ease-out both',
      },
    },
  },
  plugins: [],
};
