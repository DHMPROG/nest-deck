<script lang="ts">
  /**
   * The mixing desk: one strip per OBS audio input, and what comes out of it.
   *
   * OBS has no master volume to drive over its WebSocket, so the output section
   * shows levels and one control that OBS lacks: cut everything the audience
   * hears, then restore exactly what was open.
   */
  import { onMount } from 'svelte';
  import { fly } from 'svelte/transition';
  import ChannelStrip from './ChannelStrip.svelte';
  import Meter from './Meter.svelte';
  import { FLOOR_DB, obs } from '$lib/stores/obs.svelte';
  import { deck } from '$lib/stores/profile.svelte';

  const SWIPE_MIN_X = 60;
  const SWIPE_MAX_Y = 50;

  /** Same rule as OBS's own mixer: devices always, media only while in use. */
  const strips = $derived(
    obs.state.inputs.filter((i) => i.device || i.muted || obs.levels[i.name])
  );
  const stream = $derived(obs.peak('stream'));
  const headphones = $derived(obs.peak('headphones'));

  const readout = (db: number) =>
    db <= FLOOR_DB ? '−∞' : db >= -0.5 ? '0' : `−${Math.round(-db)}`;

  onMount(() => obs.watchLevels());

  let swipeStart: { x: number; y: number } | null = null;

  function onPointerUp(event: PointerEvent) {
    if (!swipeStart) return;
    const dx = event.clientX - swipeStart.x;
    const dy = event.clientY - swipeStart.y;
    swipeStart = null;
    if (dx > SWIPE_MIN_X && Math.abs(dy) < SWIPE_MAX_Y) void deck.previousPage();
  }
</script>

<!-- Swipe is a touch enhancement; the page tabs and arrow keys do the same. -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<main
  class="mixer"
  in:fly={{ x: 12, duration: 200, opacity: 0 }}
  onpointerdown={(e) => (swipeStart = { x: e.clientX, y: e.clientY })}
  onpointerup={onPointerUp}
  onpointercancel={() => (swipeStart = null)}
>
  {#if !obs.state.connected}
    <div class="blank">
      <i class="ph ph-plugs text-5xl" aria-hidden="true"></i>
      <h2 class="text-page-heading">Pas de liaison avec OBS</h2>
      <p>{obs.state.error ?? 'Connexion en cours…'}</p>
      <p class="hint">
        Dans OBS : Outils → Paramètres du serveur WebSocket → Activer. L’adresse et le mot de
        passe se règlent dans l’éditeur, bouton « OBS ». Le mixeur s’affiche ici dès qu’OBS répond.
      </p>
    </div>
  {:else if strips.length === 0}
    <div class="blank">
      <i class="ph ph-speaker-slash text-5xl" aria-hidden="true"></i>
      <h2 class="text-page-heading">Aucune source audio</h2>
      <p class="hint">Ajoute un micro ou une sortie audio dans OBS, elle apparaîtra ici.</p>
    </div>
  {:else}
    <div class="strips">
      {#each strips as input (input.name)}
        <ChannelStrip {input} narrow={strips.length > 4} />
      {/each}
    </div>

    <section class="outputs" aria-label="Sorties">
      <h3 class="console">Sorties</h3>
      <p class="kind">Niveau crête</p>
      <div class="pair">
        {#each [{ name: 'Stream', level: stream }, { name: 'Casque', level: headphones }] as out (out.name)}
          <div class="out">
            <p class="db">{readout(out.level[2])}<small>dB</small></p>
            <div class="meters">
              <Meter vertical db={out.level[0]} />
              <Meter vertical db={out.level[1]} />
            </div>
            <p class="console name">{out.name}</p>
          </div>
        {/each}
      </div>
      <button
        type="button"
        class="panic console"
        class:on={obs.state.panic}
        aria-pressed={obs.state.panic}
        onclick={() => obs.togglePanic()}
      >
        <i
          class="ph ph-{obs.state.panic ? 'speaker-high' : 'speaker-slash'} text-2xl"
          class:tally={obs.state.panic}
          aria-hidden="true"
        ></i>
        {obs.state.panic ? 'Rétablir le son' : 'Tout couper'}
      </button>
    </section>
  {/if}
</main>

<style>
  .mixer {
    display: flex;
    flex: 1;
    gap: 12px;
    min-height: 0;
    padding: 0 24px;
  }

  .strips {
    display: flex;
    flex: 1;
    gap: 12px;
    min-width: 0;
    overflow-x: auto;
  }

  .outputs {
    display: flex;
    flex: 0 0 210px;
    flex-direction: column;
    gap: 4px;
    padding: 14px 12px 10px;
    border: 1px solid color-mix(in srgb, var(--amber) 35%, var(--border));
    border-radius: 12px;
    background: color-mix(in srgb, var(--amber) 5%, var(--surface));
  }

  .outputs h3 {
    font-size: 14px;
    font-weight: 600;
    color: var(--amber);
  }

  .kind {
    font-size: 14px;
    color: var(--muted);
  }

  .pair {
    display: grid;
    flex: 1;
    grid-template-columns: 1fr 1fr;
    min-height: 0;
    margin: 10px 0;
  }

  .out {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
    min-height: 0;
  }

  .db {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 22px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }
  .db small {
    margin-left: 3px;
    font-size: 12px;
    color: var(--muted);
  }

  .meters {
    display: flex;
    flex: 1;
    gap: 5px;
    min-height: 0;
  }

  .name {
    font-size: 12px;
    font-weight: 600;
  }

  .panic {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 98px;
    border: 1px solid var(--live);
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    color: var(--live-text);
  }
  .panic.on {
    background: var(--live);
    color: var(--bg);
  }

  .blank {
    display: flex;
    flex: 1;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 10px;
    border: 1px dashed var(--border);
    border-radius: 12px;
    text-align: center;
  }
  .blank i,
  .hint {
    color: var(--muted);
  }
  .hint {
    max-width: 540px;
    font-size: 16px;
    line-height: 1.5;
  }
</style>
