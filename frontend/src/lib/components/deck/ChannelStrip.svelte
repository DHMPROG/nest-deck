<script lang="ts">
  import Fader from './Fader.svelte';
  import Meter from './Meter.svelte';
  import { FLOOR_DB, obs, SILENT_DB } from '$lib/stores/obs.svelte';
  import type { ObsInput } from '$lib/types';

  interface Props {
    input: ObsInput;
    /** Many strips: names wrap on two lines, and all of them reserve the room. */
    narrow?: boolean;
  }

  let { input, narrow = false }: Props = $props();

  const level = $derived(obs.levels[input.name]);
  const toStream = $derived(input.output !== 'headphones');
  const toHeadphones = $derived(input.output !== 'stream');
  const silent = $derived(input.muted || input.db <= SILENT_DB);

  const KINDS: [string, string][] = [
    ['process_output_capture', 'Application'],
    ['output_capture', 'Sortie audio'],
    ['input_capture', 'Micro'],
    ['browser', 'Navigateur'],
    ['ffmpeg', 'Média'],
    ['vlc', 'Média'],
    ['dshow', 'Capture'],
    ['av_capture', 'Capture']
  ];
  const kind = $derived(KINDS.find(([part]) => input.kind.includes(part))?.[1] ?? 'Source');
</script>

<section class="strip" class:narrow aria-label={input.name}>
  <header>
    <h3 class="console">{input.name}</h3>
    <!-- Green: signal coming in. Red: cut. -->
    <span class="led" class:cut={input.muted} class:signal={!input.muted && (level?.[0] ?? FLOOR_DB) > FLOOR_DB}></span>
  </header>
  <p class="kind">{kind}</p>
  <p class="db" class:silent>
    {silent ? '−∞' : input.db.toFixed(1).replace('-', '−').replace('.', ',')}<small>dB</small>
  </p>

  <div class="travel">
    <div class="meters">
      <Meter vertical db={level?.[0] ?? FLOOR_DB} />
      <Meter vertical db={level?.[1] ?? FLOOR_DB} />
    </div>
    <Fader
      db={input.db}
      label={input.name}
      dimmed={input.muted}
      onchange={(db) => obs.setVolume(input.name, db)}
    />
  </div>

  <button
    type="button"
    class="key console mute"
    class:on={input.muted}
    aria-pressed={input.muted}
    onclick={() => obs.toggleMute(input.name)}
  >
    {input.muted ? 'Muet' : 'Mute'}
  </button>
  <div class="routes">
    <button
      type="button"
      class="key console"
      class:on={toStream}
      aria-pressed={toStream}
      onclick={() => obs.toggleOutput(input.name, 'stream')}
    >
      Stream
    </button>
    <button
      type="button"
      class="key console"
      class:on={toHeadphones}
      aria-pressed={toHeadphones}
      onclick={() => obs.toggleOutput(input.name, 'headphones')}
    >
      Casque
    </button>
  </div>
</section>

<style>
  .strip {
    display: flex;
    flex: 1 0 136px;
    flex-direction: column;
    gap: 8px;
    max-width: 260px;
    min-width: 0;
    padding: 14px 10px 10px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface);
  }

  header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 6px;
  }

  h3 {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 1;
    line-clamp: 1;
    overflow: hidden;
    overflow-wrap: anywhere;
    font-size: 14px;
    font-weight: 600;
    line-height: 1.2;
  }

  .narrow h3 {
    -webkit-line-clamp: 2;
    line-clamp: 2;
    height: 2.4em;
  }

  .led {
    flex: none;
    width: 8px;
    height: 8px;
    margin-top: 4px;
    border-radius: 50%;
    background: var(--led-off);
  }
  .led.signal {
    background: var(--ok);
  }
  .led.cut {
    background: var(--live);
  }

  .kind {
    margin-top: -4px;
    font-size: 14px;
    color: var(--muted);
  }

  .db {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 25px;
    font-weight: 500;
    line-height: 1.1;
    color: var(--text-strong);
    font-variant-numeric: tabular-nums;
  }
  .db small {
    margin-left: 5px;
    font-size: 13px;
    color: var(--muted);
  }
  .db.silent {
    color: var(--live-text);
  }

  .travel {
    display: flex;
    flex: 1;
    justify-content: center;
    gap: 14px;
    min-height: 0;
    padding: 6px 0;
  }

  .meters {
    display: flex;
    gap: 4px;
  }

  .key {
    display: grid;
    place-items: center;
    height: 46px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
  }

  .routes {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
  }
  .routes .key {
    font-size: 11px;
    letter-spacing: 0.02em;
  }
  .routes .key.on {
    border-color: var(--amber);
    background: var(--amber-soft);
    color: var(--amber);
  }

  .mute {
    background: linear-gradient(180deg, var(--key-top), var(--key-bottom));
    font-size: 14px;
    color: var(--text);
  }
  .mute.on {
    border-color: var(--live);
    background: var(--live-soft);
    color: var(--live-text);
  }
</style>
