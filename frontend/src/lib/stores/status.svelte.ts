/**
 * Status bar feedback. `current` is the fresh result, highlighted for 2.5s;
 * `last` stays on the console afterwards as "dernière action".
 */

export type Tone = 'ok' | 'error';

export interface Toast {
  id: number;
  text: string;
  tone: Tone;
}

const LINGER_MS = 2500;

class StatusState {
  current = $state<Toast | null>(null);
  last = $state<Toast | null>(null);

  #seq = 0;
  #timer: ReturnType<typeof setTimeout> | null = null;

  show(text: string, tone: Tone) {
    if (this.#timer) clearTimeout(this.#timer);
    this.current = this.last = { id: ++this.#seq, text, tone };
    this.#timer = setTimeout(() => {
      this.current = null;
      this.#timer = null;
    }, LINGER_MS);
  }

  /** "Go Live · sent" / "OBS · offline" */
  report(label: string, message: string, tone: Tone) {
    this.show(`${label} · ${message}`, tone);
  }

  clear() {
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
    this.current = null;
  }
}

export const status = new StatusState();
