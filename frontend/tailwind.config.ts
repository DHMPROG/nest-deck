import type { Config } from 'tailwindcss';
import plugin from 'tailwindcss/plugin';
import { CATEGORY_TOKENS, themeVariables, tokens } from './src/lib/theme';

/**
 * Tailwind 4 loads this via `@config` in `app.css`. Every colour here is
 * derived from `theme.ts` — never hardcode a hex in this file.
 *
 * Each category exposes `DEFAULT` (its background) plus `accent`,
 * `accent-deep` and `text`, which yields `bg-cat-stream`,
 * `text-cat-stream-accent`, `border-cat-games-accent-deep`, etc.
 */
const category = Object.fromEntries(
  CATEGORY_TOKENS.map((name) => {
    const palette = tokens.category[name];
    return [
      name,
      {
        DEFAULT: palette.bg,
        bg: palette.bg,
        accent: palette.accent,
        'accent-deep': palette.accentDeep,
        text: palette.text
      }
    ];
  })
);

export default {
  content: ['./src/**/*.{html,js,svelte,ts}'],
  plugins: [
    // Night is the default, so the Deck is right before any script has run.
    plugin(({ addBase }) =>
      addBase({
        ':root': { ...themeVariables.night, 'color-scheme': 'dark' },
        ":root[data-theme='light']": { ...themeVariables.day, 'color-scheme': 'light' }
      })
    )
  ],
  theme: {
    extend: {
      colors: {
        cat: category,
        // Chrome that follows the day/night toggle by itself.
        app: {
          bg: 'var(--bg)',
          surface: 'var(--surface)',
          sunken: 'var(--surface-sunken)',
          text: 'var(--text)',
          muted: 'var(--muted)',
          border: 'var(--border)',
          hover: 'var(--hover)'
        },
        signal: {
          amber: 'var(--amber)',
          'amber-soft': 'var(--amber-soft)',
          'on-amber': 'var(--on-amber)',
          live: 'var(--live)',
          'live-soft': 'var(--live-soft)',
          'live-text': 'var(--live-text)',
          ok: 'var(--ok)'
        }
      },
      boxShadow: {
        rest: 'inset 0 1px 0 var(--key-edge), var(--key-shadow)',
        hover: 'var(--overlay-shadow)'
      },
      borderRadius: {
        // A console has corners: everything is a notch squarer than Tailwind.
        lg: '6px',
        xl: '8px',
        '2xl': '10px',
        tile: tokens.radius.tile,
        container: tokens.radius.container,
        pill: tokens.radius.pill
      },
      fontFamily: {
        sans: ['IBM Plex Sans Condensed', 'system-ui', 'sans-serif'],
        mono: ['IBM Plex Mono', 'ui-monospace', 'monospace']
      },
      fontSize: {
        'tile-title': ['21px', { lineHeight: '1.1', fontWeight: '600' }],
        'page-heading': ['22px', { lineHeight: '1.25', fontWeight: '600' }],
        body: ['16px', { lineHeight: '1.45', fontWeight: '400' }],
        label: ['14px', { lineHeight: '1.4', fontWeight: '500' }]
      },
      spacing: {
        page: '24px'
      }
    }
  }
} satisfies Config;
