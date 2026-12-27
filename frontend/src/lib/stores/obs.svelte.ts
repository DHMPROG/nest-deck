/**
 * Live mirror of OBS, shared by the tiles, the ON AIR badge and the mixer.
 *
 * The backend pushes the whole state on every change; this store only adds what
 * must feel instant on a touch screen: clocks that tick between two pushes, and
 * faders that follow the finger instead of the round trip.
 */

import { api, ApiError } from '$lib/services/api';
import { subscribeToMeters } from '$lib/services/sse';
import { status } from '$lib/stores/status.svelte';
import type { ObsInput, ObsLiveState, ObsOutput } from '$lib/types';

/** [left, right, before the fader], in dB. */
export type Levels = [number, number, number];

export const FLOOR_DB = -60;
/** Below this the fader is closed; OBS itself stops at -100. */
export const SILENT_DB = -100;

const OFFLINE: ObsLiveState = {
  connected: false,
  address: '',
  error: null,
  version: null,
  scene: null,
  scenes: [],
  stream: { active: false, reconnecting: false, duration_ms: 0, health: null },
  record: { active: false, paused: false, duration_ms: 0 },
  replay: null,
  vcam: null,
  inputs: [],
  panic: false
};

/** Ignore OBS's echo of a fader for this long after the last local move. */
const HOLD_MS = 400;
/** Gap between two volume requests while dragging. */
const SEND_GAP_MS = 40;

/** Speech reaches this at the mic; room noise normally does not. */
const TALK_DB = -35;
/** Tenths of a second of speech before saying so, and to forget it. */
const TALK_ON = 6;
const TALK_MAX = 25;

class ObsLive {
  state = $state<ObsLiveState>(OFFLINE);
  levels = $state.raw<Record<string, Levels>>({});

  #now = $state(0);
  #receivedAt = $state(0);
  #talk = $state(0);

  #held = new Map<string, number>();
  #queue = new Map<string, number>();
  #sending = new Set<string>();

  #meterUsers = 0;
  #closeMeters: (() => void) | null = null;

  /** Ticking clocks, extrapolated from the last push. */
  streamMs = $derived(this.#clock(this.state.stream.duration_ms, this.state.stream.active));
  recordMs = $derived(
    this.#clock(
      this.state.record.duration_ms,
      this.state.record.active && !this.state.record.paused
    )
  );

  /** Speaking into a muted mic while someone may be listening. */
  talkingMuted = $derived(
    this.#talk >= TALK_ON &&
      !this.state.panic &&
      (this.state.stream.active || this.state.record.active)
  );

  #clock(ms: number, running: boolean): number {
    return running ? ms + Math.max(0, this.#now - this.#receivedAt) : ms;
  }

  /** Start ticking. Returns the function that stops it. */
  connect(): () => void {
    this.#now = performance.now();
    const timer = setInterval(() => (this.#now = performance.now()), 1000);
    return () => clearInterval(timer);
  }

  async refresh() {
    try {
      this.apply(await api.obsLive());
    } catch {
      // The Deck already shows that the backend is unreachable.
      this.state = OFFLINE;
    }
  }

  apply(next: ObsLiveState) {
    const now = performance.now();
    for (const input of next.inputs) {
      if ((this.#held.get(input.name) ?? 0) < now) continue;
      const mine = this.input(input.name);
      if (mine) input.db = mine.db;
    }
    this.#receivedAt = this.#now = now;
    this.state = next;
  }

  input(name: string): ObsInput | undefined {
    return this.state.inputs.find((i) => i.name === name);
  }

  // -- mixer -----------------------------------------------------------------

  setVolume(name: string, db: number) {
    const input = this.input(name);
    if (!input) return;
    input.db = db;
    this.#held.set(name, performance.now() + HOLD_MS);
    this.#queue.set(name, db);
    void this.#send(name);
  }

  /** One request at a time per fader, always with the latest position. */
  async #send(name: string) {
    if (this.#sending.has(name)) return;
    this.#sending.add(name);
    try {
      while (this.#queue.has(name)) {
        const db = this.#queue.get(name)!;
        this.#queue.delete(name);
        await api.obsInput({ name, db: Math.round(db * 10) / 10 });
        this.#held.set(name, performance.now() + HOLD_MS);
        await new Promise((done) => setTimeout(done, SEND_GAP_MS));
      }
    } catch (cause) {
      this.#queue.delete(name);
      this.#held.delete(name);
      this.#fail(name, cause);
    } finally {
      this.#sending.delete(name);
    }
  }

  async toggleMute(name: string) {
    const input = this.input(name);
    if (!input) return;
    input.muted = !input.muted;
    try {
      await api.obsInput({ name, muted: input.muted });
    } catch (cause) {
      this.#fail(name, cause);
    }
  }

  /** Flip one destination. The last one stays: silencing is what MUTE is for. */
  async toggleOutput(name: string, side: 'stream' | 'headphones') {
    const input = this.input(name);
    if (!input) return;
    const toStream = input.output !== 'headphones';
    const toHeadphones = input.output !== 'stream';

    let next: ObsOutput;
    if (side === 'stream') {
      if (toStream && !toHeadphones) return this.#keepOne(name);
      next = toStream ? 'headphones' : 'both';
    } else {
      if (toHeadphones && !toStream) return this.#keepOne(name);
      next = toHeadphones ? 'stream' : 'both';
    }

    input.output = next;
    try {
      await api.obsInput({ name, output: next });
    } catch (cause) {
      this.#fail(name, cause);
    }
  }

  #keepOne(name: string) {
    status.report(name, 'dernière sortie, utilise MUTE pour couper', 'error');
  }

  async togglePanic() {
    const on = !this.state.panic;
    try {
      this.apply(await api.obsPanic(on));
      status.report('Stream', on ? 'tout est coupé' : 'son rétabli', on ? 'error' : 'ok');
    } catch (cause) {
      this.#fail('Tout couper', cause);
    }
  }

  #fail(what: string, cause: unknown) {
    status.report(what, cause instanceof ApiError ? cause.message : String(cause), 'error');
    void this.refresh(); // undo the optimistic change
  }

  // -- meters ----------------------------------------------------------------

  /** Listen to the audio levels. Shared: the stream closes with its last user. */
  watchLevels(): () => void {
    this.#meterUsers++;
    this.#closeMeters ??= subscribeToMeters((levels) => {
      this.levels = levels;
      this.#listenForMutedTalk(levels);
    });
    return () => {
      this.#meterUsers--;
      if (this.#meterUsers > 0) return;
      this.#closeMeters?.();
      this.#closeMeters = null;
      this.levels = {};
    };
  }

  #listenForMutedTalk(levels: Record<string, Levels>) {
    const talking = this.state.inputs.some(
      (i) => i.mic && i.muted && (levels[i.name]?.[2] ?? FLOOR_DB) > TALK_DB
    );
    const next = talking ? Math.min(TALK_MAX, this.#talk + 1) : Math.max(0, this.#talk - 1);
    if (next !== this.#talk) this.#talk = next;
  }

  /** Loudest channel among the inputs a destination receives. */
  peak(side: 'stream' | 'headphones'): Levels {
    const without: ObsOutput = side === 'stream' ? 'headphones' : 'stream';
    let left = FLOOR_DB;
    let right = FLOOR_DB;
    for (const input of this.state.inputs) {
      const level = this.levels[input.name];
      if (!level || input.muted || input.output === without) continue;
      left = Math.max(left, level[0]);
      right = Math.max(right, level[1]);
    }
    return [left, right, Math.max(left, right)];
  }
}

export const obs = new ObsLive();

/** 3725000 -> "01:02:05" */
export function timecode(ms: number): string {
  const total = Math.floor(ms / 1000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(Math.floor(total / 3600))}:${pad(Math.floor(total / 60) % 60)}:${pad(total % 60)}`;
}
