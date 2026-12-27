<script lang="ts">
  import { Spring } from 'svelte/motion';
  import { api } from '$lib/services/api';
  import * as sound from '$lib/services/sound';
  import { editMode } from '$lib/stores/editMode.svelte';
  import { obs } from '$lib/stores/obs.svelte';
  import { status } from '$lib/stores/status.svelte';
  import { signalOf } from '$lib/signal';
  import { tileIcon, tileLabel } from '$lib/types';
  import type { TileSlot } from '$lib/types';

  interface Props {
    slot: TileSlot;
    index: number;
    /** Edit mode: the ✕ badge was tapped. */
    onremove?: (slot: TileSlot) => void;
    /** An empty slot was tapped: pick the action that fills it. */
    onchoose?: (slot: TileSlot) => void;
    /** Denser grid: shrink the icon and text so a 6x6 stays legible. */
    compact?: boolean;
  }

  let { slot, index, onremove, onchoose, compact = false }: Props = $props();

  type Phase = 'idle' | 'pending' | 'ok' | 'error';
  let phase = $state<Phase>('idle');

  /** What OBS says about this tile: on air, live, muted, offline… */
  const signal = $derived(signalOf(slot.tile?.action, obs.state, obs.streamMs, obs.recordMs));

  /**
   * Ending a live takes two taps. A finger that slips on the same tile that
   * started the stream would otherwise cut it off in front of everyone.
   */
  const CONFIRM_MS = 3000;
  let armed = $state(false);
  let armTimer: ReturnType<typeof setTimeout> | null = null;

  function disarm() {
    if (armTimer) clearTimeout(armTimer);
    armTimer = null;
    armed = false;
  }

  const LONG_PRESS_MS = 500;
  const MOVE_TOLERANCE = 12;

  const reduced =
    typeof window !== 'undefined' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Spec: scale to 0.94 on press, back to 1 on release.
  const scale = new Spring(1, { stiffness: 0.4, damping: 0.25 });

  let holdTimer: ReturnType<typeof setTimeout> | null = null;
  let start = { x: 0, y: 0 };
  let moved = false;

  function press(event: PointerEvent) {
    moved = false;
    start = { x: event.clientX, y: event.clientY };
    if (!reduced) scale.target = 0.94;

    holdTimer = setTimeout(() => {
      holdTimer = null;
      if (moved) return;
      sound.enterEdit();
      editMode.enter();
    }, LONG_PRESS_MS);
  }

  function track(event: PointerEvent) {
    if (moved) return;
    const dx = Math.abs(event.clientX - start.x);
    const dy = Math.abs(event.clientY - start.y);
    if (dx > MOVE_TOLERANCE || dy > MOVE_TOLERANCE) {
      // A swipe or a drag — not a tap.
      moved = true;
      cancelHold();
      scale.target = 1;
    }
  }

  function cancelHold() {
    if (holdTimer) clearTimeout(holdTimer);
    holdTimer = null;
  }

  function release() {
    // `holdTimer` is still pending on a quick tap, and null once the 500ms
    // long press has already fired.
    const wasTap = holdTimer !== null;
    cancelHold();
    scale.target = 1;
    if (moved) return;

    if (!slot.tile) {
      // Adding is a normal action — no need to be in edit mode first.
      if (wasTap) onchoose?.(slot);
      return;
    }

    // On a filled tile, edit mode means dragging and the ✕ badge. Changing what
    // a tile does is an Editor job — the Hub has no keyboard to configure one.
    if (editMode.active) return;
    if (wasTap) void fire();
  }

  function abort() {
    cancelHold();
    scale.target = 1;
  }

  function remove(event: PointerEvent) {
    // Must not bubble: the background handler would leave edit mode.
    event.stopPropagation();
    onremove?.(slot);
  }

  /** A quick overshoot-and-settle pop, so a success feels physically confirmed. */
  function pop() {
    if (reduced) return;
    scale.set(1.06, { instant: true });
    scale.target = 1;
  }

  async function fire() {
    const tile = slot.tile;
    if (!tile || phase === 'pending') return;

    sound.click();
    if (signal.risky && !armed) {
      armed = true;
      armTimer = setTimeout(disarm, CONFIRM_MS);
      return;
    }
    disarm();
    phase = 'pending';
    // Stay pressed in while the action is in flight — the held button *is* the
    // "sending" indicator, so there's no spinner loop.
    if (!reduced) scale.target = 0.96;
    const label = tileLabel(slot.tile);

    try {
      const result = await api.fire(tile.id);
      phase = result.status === 'ok' ? 'ok' : 'error';
      status.report(label, result.message, result.status === 'ok' ? 'ok' : 'error');
      if (result.status === 'ok') {
        sound.success();
        pop();
      } else {
        sound.failure();
        if (!reduced) scale.target = 1;
      }
    } catch (cause) {
      phase = 'error';
      status.report(label, cause instanceof Error ? cause.message : 'failed', 'error');
      sound.failure();
      if (!reduced) scale.target = 1;
    }

    setTimeout(() => (phase = 'idle'), 420);
  }
</script>

<!-- The cell is the unit svelte-dnd-action drags, so the ✕ badge travels with
     the tile instead of being left behind. -->
<div
  class="cell tile-in"
  class:wiggle={editMode.active}
  class:compact
  style="--i: {index}"
>
  {#if slot.tile}
    <button
      type="button"
      class="tile {armed ? 'live' : signal.tone}"
      class:armed
      class:is-ok={phase === 'ok'}
      class:is-error={phase === 'error'}
      class:is-pending={phase === 'pending'}
      style="transform: scale({scale.current})"
      onpointerdown={press}
      onpointermove={track}
      onpointerup={release}
      onpointercancel={abort}
      onpointerleave={abort}
      aria-label={tileLabel(slot.tile)}
    >
      <span class="led" class:tally={armed || signal.tone === 'live'}></span>
      <span class="face">
        <i class="ph ph-{tileIcon(slot.tile)} icon" aria-hidden="true"></i>
        <span class="text-tile-title title">{tileLabel(slot.tile)}</span>
        <span class="console subtitle">{armed ? 'Encore pour couper' : signal.text}</span>
      </span>
    </button>

    {#if editMode.active}
      <button
        type="button"
        class="badge"
        onpointerup={remove}
        aria-label="Retirer {tileLabel(slot.tile)}"
      >
        <i class="ph ph-x" aria-hidden="true"></i>
      </button>
    {/if}
  {:else}
    <button
      type="button"
      class="empty"
      class:addable={editMode.active}
      style="transform: scale({scale.current})"
      onpointerdown={press}
      onpointermove={track}
      onpointerup={release}
      onpointercancel={abort}
      onpointerleave={abort}
      aria-label="Ajouter une action"
    >
      <i class="ph ph-plus text-4xl" aria-hidden="true"></i>
    </button>
  {/if}
</div>

<style>
  .cell {
    position: relative;
    min-width: 0;
    min-height: 0;
    /* Stops the browser claiming the gesture before we classify it. */
    touch-action: none;
  }

  .tile,
  .empty {
    width: 100%;
    height: 100%;
    border-radius: 12px;
    touch-action: none;
  }

  /* A key cap: pilot light on top, engraving at the bottom. */
  .tile {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: space-between;
    padding: 16px 18px;
    border: 1px solid var(--border);
    text-align: left;
    background: linear-gradient(180deg, var(--key-top), var(--key-bottom));
    color: var(--text);
    box-shadow:
      inset 0 1px 0 var(--key-edge),
      var(--key-shadow);
    cursor: pointer;
    transition: box-shadow 140ms ease;
  }

  .led {
    flex: none;
    width: 34px;
    height: 4px;
    border-radius: 2px;
    /* Unlit unless it means something; the page's colour is on its tab. */
    background: var(--led-off);
  }

  .tile.on {
    border-color: var(--amber);
    color: var(--amber);
  }
  .tile.on .led {
    background: var(--amber);
    box-shadow: 0 0 12px color-mix(in srgb, var(--amber) 60%, transparent);
  }

  .tile.live {
    border-color: var(--live);
    color: var(--live-text);
  }
  .tile.live .led {
    background: var(--live);
    box-shadow: 0 0 12px color-mix(in srgb, var(--live) 65%, transparent);
  }
  .tile.armed {
    background: var(--live-soft);
  }

  /* OBS closed, or a scene it no longer has: still tappable, visibly asleep. */
  .tile.off .icon,
  .tile.off .title {
    opacity: 0.5;
  }

  /* Held while an action is in flight: a real pressed-in key, no spinner. */
  .tile.is-pending {
    box-shadow: inset 0 3px 8px rgb(0 0 0 / 0.45);
  }
  .tile.is-pending .icon {
    opacity: 0.5;
    transition: opacity 120ms ease;
  }

  .face {
    display: flex;
    flex-direction: column;
    max-width: 100%;
    min-width: 0;
  }

  .icon {
    font-size: 40px;
    line-height: 1;
  }

  .title {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    overflow-wrap: anywhere;
    margin-top: 10px;
    color: var(--text-strong);
  }

  .subtitle {
    margin-top: 5px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 12px;
    letter-spacing: 0.05em;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .on .subtitle,
  .live .subtitle {
    color: inherit;
  }

  /* 6x6 leaves roughly half the height per tile, so scale the contents down
     rather than letting the icon push the label out. */
  .compact .tile {
    padding: 10px 12px;
  }
  .compact .icon {
    font-size: 23px;
  }
  .compact .title {
    -webkit-line-clamp: 1;
    line-clamp: 1;
    margin-top: 5px;
    font-size: 17px;
  }
  .compact .subtitle {
    margin-top: 2px;
    font-size: 11px;
  }
  .compact .led {
    width: 24px;
    height: 3px;
  }

  /* Tappable at all times — adding an action does not require edit mode. Kept
     visually quiet so a full page still reads as the primary content. */
  .empty {
    display: grid;
    place-items: center;
    border: 1px dashed var(--border);
    color: var(--muted);
    opacity: 0.55;
    cursor: pointer;
  }

  .empty.addable {
    opacity: 1;
    border-style: solid;
    border-color: var(--amber);
    color: var(--amber);
    background: var(--amber-soft);
  }

  /* Delete badge, iOS-style, hanging off the top-left corner. */
  .badge {
    position: absolute;
    top: -8px;
    left: -8px;
    z-index: 2;
    display: grid;
    place-items: center;
    /* 32px visual, but the tap area is padded out to 44px below. */
    width: 32px;
    height: 32px;
    border-radius: 999px;
    background: var(--live);
    color: var(--bg);
    font-size: 16px;
    box-shadow: 0 2px 6px rgb(0 0 0 / 0.3);
    cursor: pointer;
  }

  /* Meets the 44x44 minimum touch target without growing the visible dot. */
  .badge::after {
    content: '';
    position: absolute;
    inset: -6px;
    border-radius: 999px;
  }

  /* Success: a green ring blooms out once. */
  .is-ok {
    animation: ring-ok 420ms ease-out;
  }
  @keyframes ring-ok {
    from {
      box-shadow: 0 0 0 0 color-mix(in srgb, var(--ok) 85%, transparent);
    }
    to {
      box-shadow: 0 0 0 14px transparent;
    }
  }

  /* Error: a tight, damped shake with a red ring. */
  .is-error {
    animation: shake 380ms cubic-bezier(0.36, 0.07, 0.19, 0.97);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--live) 60%, transparent);
  }
  @keyframes shake {
    0%,
    100% {
      translate: 0;
    }
    15% {
      translate: -5px;
    }
    30% {
      translate: 5px;
    }
    45% {
      translate: -3px;
    }
    60% {
      translate: 3px;
    }
    75% {
      translate: -1px;
    }
  }

  /* Edit mode wiggle. Kept — it's how the Hub signals "editable" — but each
     tile is phase-shifted by its index so the grid jiggles organically rather
     than in lockstep, and it eases smoothly. */
  .wiggle {
    animation: wiggle 260ms ease-in-out infinite alternate;
    animation-delay: calc(var(--i, 0) * -47ms);
  }
  @keyframes wiggle {
    from {
      rotate: -0.9deg;
      translate: 0 -0.5px;
    }
    to {
      rotate: 0.9deg;
      translate: 0 0.5px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .is-ok,
    .is-error,
    .wiggle {
      animation: none !important;
    }
    .is-error {
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--live) 60%, transparent);
    }
  }
</style>
