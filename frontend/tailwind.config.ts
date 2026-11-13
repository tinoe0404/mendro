import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    colors: {
      bg: 'var(--bg)',
      surface: 'var(--surface)',
      fg: 'var(--fg)',
      muted: 'var(--fg-muted)',
      border: 'var(--border)',
      hover: 'var(--hover)',
      'blue-100': 'var(--blue-100)',
      'blue-300': 'var(--blue-300)',
      'blue-500': 'var(--blue-500)',
      black: 'var(--black)',
      white: 'var(--white)',
      transparent: 'transparent',
      current: 'currentColor',
    },
    fontFamily: {
      sans: ['"Inter Variable"', 'system-ui', '-apple-system', 'sans-serif'],
      mono: [
        'ui-monospace',
        'SFMono-Regular',
        'Menlo',
        'Monaco',
        'Consolas',
        '"Liberation Mono"',
        '"Courier New"',
        'monospace',
      ],
    },
    fontWeight: {
      normal: '400',
      medium: '500',
      semibold: '600',
    },
    extend: {
      fontSize: {
        caption: ['13px', { lineHeight: '18px' }],
        body: ['14px', { lineHeight: '20px' }],
        section: ['20px', { lineHeight: '28px', letterSpacing: '-0.01em' }],
        heading: ['28px', { lineHeight: '36px', letterSpacing: '-0.01em' }],
        status: ['40px', { lineHeight: '48px' }],
      },
      borderRadius: {
        card: '12px',
        input: '10px',
        btn: '10px',
        pill: '9999px',
      },
      boxShadow: {
        sm: 'var(--shadow-sm)',
        none: 'none',
      },
      maxWidth: {
        content: '1040px',
      },
    },
  },
  plugins: [],
};

export default config;
