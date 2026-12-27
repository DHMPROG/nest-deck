/**
 * Night / day mode, driven by `data-theme` on <html> and persisted so it sticks
 * across reloads (and the 9-minute Deck refresh). Night unless told otherwise:
 * the OS preference is ignored on purpose, the console is dark by design.
 */

type Mode = 'light' | 'dark';

// Not the key of the pastel theme: a choice made for it says nothing about this one.
const KEY = 'nest-deck-regie';

class Theme {
  mode = $state<Mode>('dark');

  /** Read the saved preference and apply it. Call once on mount. */
  init() {
    if (typeof window === 'undefined') return;
    this.mode = localStorage.getItem(KEY) === 'light' ? 'light' : 'dark';
    this.#apply();
  }

  toggle() {
    this.mode = this.mode === 'dark' ? 'light' : 'dark';
    if (typeof window !== 'undefined') localStorage.setItem(KEY, this.mode);
    this.#apply();
  }

  #apply() {
    if (typeof document !== 'undefined') {
      document.documentElement.setAttribute('data-theme', this.mode);
    }
  }
}

export const theme = new Theme();
