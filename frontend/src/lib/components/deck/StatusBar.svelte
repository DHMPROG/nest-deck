<script lang="ts">
  /**
   * The strip under the grid: levels at a glance, stream health, the last
   * action, and what is connected. An alert takes the whole strip over.
   */
  import { onMount } from 'svelte';
  import Meter from './Meter.svelte';
  import { FLOOR_DB, obs } from '$lib/stores/obs.svelte';
  import { deck } from '$lib/stores/profile.svelte';
  import { status } from '$lib/stores/status.svelte';

  // Also while the mixer is open: this is what notices a muted mic.
  onMount(() => obs.watchLevels());

  /** Room for three: the mic first, then the other real devices. */
  const watched = $derived(obs.state.inputs.filter((i) => i.device).slice(0, 3));
  const health = $derived(obs.state.stream.active ? obs.state.stream.health : null);
  const unhealthy = $derived(
    !!health && (health.dropped > 1 || health.congestion > 0.5 || obs.state.stream.reconnecting)
  );
  const mutedMic = $derived(obs.state.inputs.find((i) => i.mic && i.muted));
</script>

<footer class="bar console">
  {#if obs.talkingMuted && mutedMic}
    <button type="button" class="alert" onclick={() => obs.toggleMute(mutedMic.name)}>
      <i class="ph ph-microphone-slash tally text-2xl" aria-hidden="true"></i>
      Tu parles, mais le micro est coupé
      <span class="action">Rouvrir</span>
    </button>
  {:else}
    {#if obs.state.connected}
      <div class="levels">
        {#each watched as input (input.name)}
          <div class="level">
            <span class="name" class:cut={input.muted}>{input.name}</span>
            <div class="meter"><Meter db={obs.levels[input.name]?.[0] ?? FLOOR_DB} /></div>
          </div>
        {/each}
      </div>
    {:else}
      <span class="muted">{deck.activePage?.name ?? '—'}</span>
      <span class="muted">{deck.filledCount}/{deck.slots.length} touches</span>
    {/if}

    {#if health}
      <span class="health" class:bad={unhealthy}>
        {health.kbps.toLocaleString('fr-FR')} kb/s · {health.dropped
          .toFixed(1)
          .replace('.', ',')} % perdues
      </span>
    {/if}

    <p class="last" role="status">
      {#if deck.error}
        <span class="error">{deck.error}</span>
      {:else if status.last}
        <span class="muted">Dernière action</span>
        <span
          class="text"
          class:fresh={status.current?.tone === 'ok'}
          class:error={status.last.tone === 'error'}>{status.last.text}</span
        >
      {/if}
    </p>

    <span class="link" title={obs.state.error ?? ''}>
      <span class="led" class:up={obs.state.connected}></span>OBS
    </span>
    <span class="link" title={deck.online ? 'Serveur en ligne' : 'Serveur hors ligne'}>
      <span class="led" class:up={deck.online} class:down={!deck.online}></span>PC
    </span>
    <!-- Editor shortcut for the desktop admin. -->
    <a href="/editor" target="_blank" rel="noopener" aria-label="Ouvrir l’éditeur">
      <i class="ph ph-gear text-xl" aria-hidden="true"></i>
    </a>
  {/if}
</footer>

<style>
  .bar {
    display: flex;
    flex: none;
    align-items: center;
    gap: 22px;
    height: 60px;
    margin: 0 24px;
    font-size: 12px;
    letter-spacing: 0.05em;
    white-space: nowrap;
  }

  .levels {
    display: flex;
    gap: 20px;
  }

  .level {
    display: flex;
    align-items: center;
    gap: 9px;
  }

  .name {
    max-width: 96px;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .name.cut {
    color: var(--live-text);
    text-decoration: line-through;
  }

  .meter {
    width: 84px;
  }

  .muted {
    color: var(--muted);
  }

  .health {
    color: var(--cat-meeting-deep);
    text-transform: none;
    font-variant-numeric: tabular-nums;
  }
  .health.bad {
    color: var(--live-text);
  }

  .last {
    display: flex;
    flex: 1;
    justify-content: flex-end;
    gap: 10px;
    min-width: 0;
  }
  .last .text {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    transition: color 400ms ease;
  }
  .fresh {
    color: var(--cat-meeting-deep);
  }
  .error {
    color: var(--live-text);
  }

  .link {
    display: flex;
    align-items: center;
    gap: 7px;
    color: var(--muted);
  }

  .led {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--led-off);
  }
  .led.up {
    background: var(--ok);
  }
  .led.down {
    background: var(--live);
  }

  a {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    margin: 0 -12px 0 -14px;
    color: var(--muted);
  }

  .alert {
    display: flex;
    flex: 1;
    align-items: center;
    justify-content: center;
    gap: 14px;
    height: 46px;
    border-radius: 8px;
    background: var(--live);
    font: inherit;
    font-size: 16px;
    font-weight: 600;
    letter-spacing: inherit;
    text-transform: inherit;
    color: var(--bg);
  }
  .action {
    padding: 4px 12px;
    border: 1px solid currentColor;
    border-radius: 6px;
    font-size: 13px;
  }
</style>
