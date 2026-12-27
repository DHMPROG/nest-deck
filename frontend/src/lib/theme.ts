/**
 * Design tokens — the single source of truth for colour in this app.
 *
 * The look is "Régie": a broadcast console. Graphite surfaces, one amber for
 * what is selected or on air, red kept for live / recording / muted, green for
 * healthy levels. `night` is the console itself and the default; `day` is the
 * same console in brushed aluminium, for a bright room.
 *
 * No hex literal may appear anywhere else in the codebase. `tailwind.config.ts`
 * turns both modes into CSS variables, and everything else goes through those:
 * either the generated utilities (`bg-app-surface`, `text-signal-amber`, ...),
 * `var(--…)` in a component's style, or the `tokens` object below, whose
 * values are `var(--…)` references and therefore follow the mode by themselves.
 */

const CATEGORIES = ['stream', 'pc', 'games', 'meeting', 'media'] as const;

/** The five semantic categories. Pages and categories both key off these. */
export type CategoryToken = (typeof CATEGORIES)[number];

export const CATEGORY_TOKENS: CategoryToken[] = [...CATEGORIES];

interface Palette {
  bg: string;
  accent: string;
  accentDeep: string;
  text: string;
}

interface Mode {
  category: Record<CategoryToken, Palette>;
  /** Chrome, by CSS variable name. */
  vars: Record<string, string>;
}

const night: Mode = {
  category: {
    stream: { bg: '#3A1A16', accent: '#FF5A4A', accentDeep: '#FF8A7D', text: '#FFDAD5' },
    pc: { bg: '#16293A', accent: '#4FA8FF', accentDeep: '#8CC6FF', text: '#DCEEFF' },
    games: { bg: '#371A2A', accent: '#FF5FA8', accentDeep: '#FF9CC9', text: '#FFDFEE' },
    meeting: { bg: '#163022', accent: '#3DDC84', accentDeep: '#7FEBAF', text: '#D8F8E6' },
    media: { bg: '#2A1E3C', accent: '#B07CFF', accentDeep: '#CDABFF', text: '#ECE1FF' }
  },
  vars: {
    bg: '#16171A',
    surface: '#1F2125',
    'surface-sunken': '#0F1012',
    text: '#E8E6E1',
    'text-strong': '#F2F0EB',
    muted: '#8B8D93',
    border: '#33363C',
    hover: 'rgb(255 255 255 / 0.06)',
    // A key cap: lit from above, with a fine highlight on its top edge.
    'key-top': '#27292E',
    'key-bottom': '#1E2024',
    'key-edge': 'rgb(255 255 255 / 0.06)',
    'key-shadow': '0 6px 16px rgb(0 0 0 / 0.35)',
    'led-off': '#3A3D43',
    // Fader caps and their slot.
    'cap-top': '#5A5D63',
    'cap-bottom': '#2E3035',
    scale: '#3A3D43',
    amber: '#FFB547',
    'amber-soft': '#2E2817',
    'on-amber': '#241703',
    live: '#FF5A4A',
    'live-soft': '#3A1512',
    'live-text': '#FF8A7D',
    ok: '#3DDC84',
    'overlay-shadow': '0 12px 40px rgb(0 0 0 / 0.55)',
    backdrop: 'rgb(0 0 0 / 0.6)'
  }
};

const day: Mode = {
  category: {
    stream: { bg: '#F8DCD8', accent: '#D93A2B', accentDeep: '#A8261A', text: '#4A0F0A' },
    pc: { bg: '#D6E7F6', accent: '#0F6FC9', accentDeep: '#0A4F92', text: '#0A2540' },
    games: { bg: '#F6DAE7', accent: '#CF2B7A', accentDeep: '#9C1B59', text: '#4A0E2C' },
    meeting: { bg: '#D6EEDD', accent: '#1F9A50', accentDeep: '#176B39', text: '#0F3A1A' },
    media: { bg: '#E6DAF6', accent: '#8544CC', accentDeep: '#632E9C', text: '#2E0F4A' }
  },
  vars: {
    bg: '#E2E0DA',
    surface: '#F1EFEA',
    'surface-sunken': '#D3D1CA',
    text: '#1B1C1F',
    'text-strong': '#0F1012',
    muted: '#5A5C62',
    border: '#BDBAB2',
    hover: 'rgb(0 0 0 / 0.06)',
    'key-top': '#FBFAF7',
    'key-bottom': '#E9E7E1',
    'key-edge': 'rgb(255 255 255 / 0.9)',
    'key-shadow': '0 3px 8px rgb(60 55 45 / 0.18)',
    'led-off': '#C3C0B8',
    'cap-top': '#FFFFFF',
    'cap-bottom': '#C9C6BE',
    scale: '#B4B1A9',
    amber: '#8F5400',
    'amber-soft': '#F7E6C8',
    'on-amber': '#FFFFFF',
    live: '#C93224',
    'live-soft': '#F8DCD8',
    'live-text': '#A8261A',
    ok: '#1F9A50',
    'overlay-shadow': '0 12px 40px rgb(60 55 45 / 0.35)',
    backdrop: 'rgb(30 28 24 / 0.4)'
  }
};

/** Same in both modes: a level meter is always lights on a black well. */
const fixed: Record<string, string> = {
  well: '#0B0C0E',
  'meter-ok': '#3DDC84',
  'meter-hot': '#FFB547',
  'meter-clip': '#FF5A4A'
};

function cssVariables({ category, vars }: Mode): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [name, value] of Object.entries({ ...vars, ...fixed })) out[`--${name}`] = value;
  for (const name of CATEGORIES) {
    out[`--cat-${name}`] = category[name].bg;
    out[`--cat-${name}-accent`] = category[name].accent;
    out[`--cat-${name}-deep`] = category[name].accentDeep;
    out[`--cat-${name}-text`] = category[name].text;
  }
  return out;
}

/** Injected into the stylesheet by `tailwind.config.ts`. */
export const themeVariables = { night: cssVariables(night), day: cssVariables(day) };

function paletteOf(name: CategoryToken): Palette {
  return {
    bg: `var(--cat-${name})`,
    accent: `var(--cat-${name}-accent)`,
    accentDeep: `var(--cat-${name}-deep)`,
    text: `var(--cat-${name}-text)`
  };
}

export type CategoryPalette = Palette;

export const tokens = {
  category: Object.fromEntries(CATEGORIES.map((name) => [name, paletteOf(name)])) as Record<
    CategoryToken,
    Palette
  >,
  signal: {
    amber: 'var(--amber)',
    live: 'var(--live)',
    ok: 'var(--ok)',
    muted: 'var(--muted)'
  },
  radius: { tile: '12px', container: '14px', pill: '8px' }
} as const;

/** Narrow an arbitrary backend string to a known token, falling back to `pc`. */
export function asCategoryToken(value: string | null | undefined): CategoryToken {
  return CATEGORIES.includes(value as CategoryToken) ? (value as CategoryToken) : 'pc';
}

/** Palette for a category, safe against unknown values coming from the API. */
export function categoryPalette(value: string | null | undefined): Palette {
  return tokens.category[asCategoryToken(value)];
}

/**
 * Grid geometry, mirrored from the backend. 5x3 is the default that fits the
 * Nest Hub's 1280x800 panel comfortably; each page can go up to 6x6, past
 * which tiles stop being reliable touch targets.
 */
export const GRID = {
  rows: 3,
  cols: 5,
  slots: 15,
  minRows: 3,
  maxRows: 6,
  minCols: 5,
  maxCols: 6
} as const;

/** A page's grid, falling back to the default when it is not loaded yet. */
export function gridOf(page: { rows?: number; cols?: number } | null | undefined) {
  return { rows: page?.rows ?? GRID.rows, cols: page?.cols ?? GRID.cols };
}
