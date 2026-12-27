/**
 * Wire types — these mirror `backend/app/models.py` and `backend/app/schemas.py`.
 * Keep them in sync when the backend schema changes.
 */

import type { CategoryToken } from './theme';

export type ActionType =
  | 'demo'
  | 'fetch'
  | 'obs'
  | 'spotify'
  | 'pc'
  | 'meeting'
  | 'launcher'
  | 'open';

export interface Category {
  id: string;
  name: string;
  /** One of the five design tokens. */
  color: CategoryToken | string;
  icon: string;
}

export interface Action {
  id: string;
  category_id: string;
  label: string;
  /** Phosphor icon name, e.g. `broadcast`. */
  icon: string;
  type: ActionType;
  endpoint: string | null;
  params: Record<string, unknown>;
  /**
   * True for catalog entries. A tile never holds one: dropping a template on a
   * slot gives that tile its own copy (`template: false`), edited separately.
   */
  template: boolean;
}

export interface Profile {
  id: string;
  name: string;
  icon: string;
  active: boolean;
  created_at: string;
}

export interface Page {
  id: string;
  profile_id: string;
  name: string;
  color: CategoryToken | string;
  position: number;
  icon: string;
  /** Grid geometry, per page: 3-6 rows by 5-6 columns. */
  rows: number;
  cols: number;
}

export interface Tile {
  id: string;
  page_id: string;
  action_id: string | null;
  row: number;
  col: number;
  custom_label: string | null;
  custom_icon: string | null;
  /** Inlined by the backend so the Deck renders in one round-trip. */
  action: Action | null;
}

/** One of the 15 grid slots. `tile` is null for an empty slot. */
export interface TileSlot {
  row: number;
  col: number;
  tile: Tile | null;
}

/** An application discovered on the host, for the launcher picker. */
export interface InstalledApp {
  name: string;
  path: string;
}

export interface BrowseEntry {
  name: string;
  path: string;
  kind: 'dir' | 'file';
}

export interface BrowseResult {
  path: string | null;
  parent: string | null;
  entries: BrowseEntry[];
}

/** A Chromecast / Nest Hub found on the network (desktop app). */
export interface CastDevice {
  uuid: string;
  name: string;
  model: string;
  host: string;
  port: number;
}

export interface CastStatus {
  connected: boolean;
  device: CastDevice | null;
  casting?: boolean;
  current_app?: string | null;
  deck_url?: string;
}

/** What OBS exposes to the Editor's pickers (`GET /api/obs/state`). */
export interface ObsState {
  connected: boolean;
  /** host:port actually tried. */
  address: string;
  error?: string;
  version?: string;
  current_scene?: string | null;
  scenes: { name: string; sources: string[] }[];
  /** Mutable inputs, real devices (mic, desktop audio) first. */
  audio_inputs: { name: string; device: boolean }[];
}

/** Where an input goes: the audience, your ears, or both. */
export type ObsOutput = 'stream' | 'both' | 'headphones';

export interface ObsInput {
  name: string;
  /** OBS input kind, e.g. `wasapi_input_capture`. */
  kind: string;
  /** A real device (mic, desktop, app) rather than a media or browser source. */
  device: boolean;
  mic: boolean;
  db: number;
  muted: boolean;
  output: ObsOutput;
}

/** Live mirror of OBS (`GET /api/obs/live`, then `obs_state` events). */
export interface ObsLiveState {
  connected: boolean;
  address: string;
  error: string | null;
  version: string | null;
  scene: string | null;
  scenes: string[];
  stream: {
    active: boolean;
    reconnecting: boolean;
    duration_ms: number;
    health: { kbps: number; dropped: number; congestion: number } | null;
  };
  record: { active: boolean; paused: boolean; duration_ms: number };
  /** null when the replay buffer / virtual camera is not set up in OBS. */
  replay: boolean | null;
  vcam: boolean | null;
  inputs: ObsInput[];
  /** Everything the audience hears is muted by the panic button. */
  panic: boolean;
}

/** Outcome of "import my OBS scenes". */
export interface SceneImport {
  page_id: string | null;
  added: string[];
  /** Tiles whose scene no longer exists in OBS. Reported, never deleted. */
  stale: string[];
  total: number;
  new_pages: string[];
  new_tiles: string[];
}

export interface FireResult {
  status: 'ok' | 'error';
  message: string;
  duration_ms: number;
}

/** SSE payloads broadcast by the backend on every mutation. */
export type DeckEvent =
  | { type: 'profile_activated'; payload: { profile_id: string } }
  | { type: 'profile_updated'; payload: { profile_id: string } }
  | { type: 'page_updated'; payload: { page_id: string } }
  | { type: 'tile_updated'; payload: { tile_id: string; page_id: string } }
  | { type: 'action_fired'; payload: { tile_id: string; status: string } };

/** What a tile actually shows, after applying per-tile overrides. */
export function tileLabel(tile: Tile | null): string {
  return tile?.custom_label ?? tile?.action?.label ?? '';
}

export function tileIcon(tile: Tile | null): string {
  return tile?.custom_icon ?? tile?.action?.icon ?? 'plus';
}
