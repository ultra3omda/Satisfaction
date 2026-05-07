import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#1F4E79',
          dark: '#0F2A44',
          light: '#2E75B6',
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
