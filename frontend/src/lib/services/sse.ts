/**
 * Server-Sent Events subscription.
 *
 * The backend emits one named event per mutation (`tile_updated`,
 * `page_updated`, `profile_activated`, ...) plus a `ping` every 15s so idle
 * connections are not dropped by a proxy or by the Nest Hub's Chromium.
 *
 * `EventSource` reconnects on its own, so the only thing to handle here is
 * surfacing the connection state.
 */

import type { ObsLiveState } from '$lib/types';

const BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '');

export interface EventHandlers {
  profile_activated?: (payload: { profile_id: string }) => void;
  profile_updated?: (payload: { profile_id: string }) => void;
  page_updated?: (payload: { page_id: string }) => void;
  tile_updated?: (payload: { tile_id: string; page_id: string }) => void;
  action_fired?: (payload: { tile_id: string; status: string }) => void;
  /** A catalog entry was created, edited or removed. */
  action_updated?: (payload: { action_id: string }) => void;
  /** A category was created, renamed or removed. */
  category_updated?: (payload: { category_id: string }) => void;
  /** OBS changed scene, went live, moved a fader… Carries the whole state. */
  obs_state?: (payload: ObsLiveState) => void;
  /** Connection came up (also fires after an automatic reconnect). */
  onopen?: () => void;
  /** Connection dropped; EventSource will retry by itself. */
  onerror?: () => void;
}

const EVENT_NAMES = [
  'profile_activated',
  'profile_updated',
  'page_updated',
  'tile_updated',
  'action_fired',
  'action_updated',
  'category_updated',
  'obs_state'
] as const;

/**
 * Opens the stream. Returns a function that closes it — call it on unmount.
 * Returns a no-op during SSR, where `EventSource` does not exist.
 */
export function subscribeToEvents(handlers: EventHandlers): () => void {
  if (typeof EventSource === 'undefined') return () => {};

  const source = new EventSource(`${BASE}/api/events`);

  source.onopen = () => handlers.onopen?.();
  source.onerror = () => handlers.onerror?.();

  for (const name of EVENT_NAMES) {
    const handler = handlers[name];
    if (!handler) continue;
    source.addEventListener(name, (event) => {
      try {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (handler as (payload: any) => void)(JSON.parse((event as MessageEvent).data));
      } catch {
        // A malformed frame must not kill the stream.
      }
    });
  }

  return () => source.close();
}

/**
 * Audio levels, `{input: [left dB, right dB, pre-fader dB]}`, ten times a
 * second. Its own stream: OBS only computes them while someone listens.
 */
export function subscribeToMeters(
  onlevels: (levels: Record<string, [number, number, number]>) => void
): () => void {
  if (typeof EventSource === 'undefined') return () => {};

  const source = new EventSource(`${BASE}/api/obs/meters`);
  source.addEventListener('meters', (event) => {
    try {
      onlevels(JSON.parse((event as MessageEvent).data));
    } catch {
      // A malformed frame must not kill the stream.
    }
  });
  // A dead stream must not leave the meters frozen at their last level.
  source.onerror = () => onlevels({});

  return () => source.close();
}
