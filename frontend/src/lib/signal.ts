/**
 * What a tile should light up as, given what OBS is doing. Amber means
 * selected / on air, red means live, recording or muted — never "just pressed".
 */

import { timecode } from '$lib/stores/obs.svelte';
import type { Action, ObsLiveState } from '$lib/types';

export interface Signal {
  tone: 'idle' | 'on' | 'live' | 'off';
  /** The line under the label. */
  text: string;
  /** Pressing now would end the live: ask for a second tap. */
  risky?: boolean;
}

const TYPE_LABEL: Record<Action['type'], string> = {
  demo: 'Démo',
  fetch: 'Webhook',
  obs: 'OBS',
  spotify: 'Spotify',
  pc: 'Clavier',
  meeting: 'Réunion',
  launcher: 'Logiciel',
  open: 'Lien'
};

/** Subtitle of a tile that has nothing live to say. */
export function kindLabel(action: Action | null | undefined): string {
  if (!action) return '';
  if (action.type === 'pc') {
    const combo = action.params.combo;
    if (Array.isArray(combo) && String(combo[0]).startsWith('media_')) return 'Média';
    if (action.params.launch) return 'Logiciel';
    if (action.params.text) return 'Texte';
  }
  if (action.type === 'obs') {
    switch (action.params.request) {
      case 'SetCurrentProgramScene':
        return 'Scène';
      case 'ToggleSceneItem':
        return 'Source';
      case 'SaveReplayBuffer':
        return 'Replay';
    }
  }
  return TYPE_LABEL[action.type];
}

export function signalOf(
  action: Action | null | undefined,
  obs: ObsLiveState,
  streamMs: number,
  recordMs: number
): Signal {
  const idle: Signal = { tone: 'idle', text: kindLabel(action) };
  // An action with its own address talks to another OBS than the one mirrored.
  if (!action || action.type !== 'obs' || action.endpoint) return idle;
  if (!obs.connected) return { tone: 'off', text: 'OBS hors ligne' };

  const request = action.params.request;
  const args = (action.params.args ?? {}) as Record<string, unknown>;

  switch (request) {
    case 'SetCurrentProgramScene': {
      const scene = String(args.sceneName ?? '');
      if (scene === obs.scene) return { tone: 'on', text: 'À l’antenne' };
      if (!obs.scenes.includes(scene)) return { tone: 'off', text: 'Introuvable' };
      return idle;
    }
    case 'ToggleStream':
    case 'StartStream':
    case 'StopStream':
      if (!obs.stream.active) return { tone: 'idle', text: 'Hors ligne' };
      return {
        tone: 'live',
        text: obs.stream.reconnecting ? 'Reconnexion…' : timecode(streamMs),
        risky: request !== 'StartStream'
      };
    case 'ToggleRecord':
    case 'StartRecord':
    case 'StopRecord':
    case 'ToggleRecordPause':
      if (!obs.record.active) return { tone: 'idle', text: 'Arrêté' };
      return obs.record.paused
        ? { tone: 'on', text: 'En pause' }
        : { tone: 'live', text: `REC ${timecode(recordMs)}` };
    case 'ToggleInputMute': {
      const input = obs.inputs.find((i) => i.name === args.inputName);
      if (!input) return { tone: 'off', text: 'Introuvable' };
      return input.muted ? { tone: 'live', text: 'Muet' } : { tone: 'idle', text: 'Ouvert' };
    }
    case 'SaveReplayBuffer':
      return obs.replay ? { tone: 'idle', text: 'Replay prêt' } : { tone: 'off', text: 'Replay arrêté' };
    case 'ToggleReplayBuffer':
      return obs.replay ? { tone: 'on', text: 'Replay actif' } : { tone: 'idle', text: 'Replay arrêté' };
    case 'ToggleVirtualCam':
      return obs.vcam ? { tone: 'on', text: 'Active' } : { tone: 'idle', text: 'Arrêtée' };
  }
  return idle;
}
