<script lang="ts">
  /**
   * A vertical fader. The cap moves by as much as the finger does, from where
   * it was: landing anywhere on the track never makes the level jump, which
   * matters when people are listening.
   */
  import { SILENT_DB } from '$lib/stores/obs.svelte';

  interface Props {
    db: number;
    label: string;
    dimmed?: boolean;
    onchange: (db: number) => void;
  }

  let { db, label, dimmed = false, onchange }: Props = $props();

  // Cubic taper, like the faders in OBS: half way down is about -18 dB.
  const MIN_POSITION = 0.01;
  const toPosition = (value: number) => Math.min(1, value <= SILENT_DB ? 0 : 10 ** (value / 60));
  const toDb = (position: number) =>
    position <= MIN_POSITION ? SILENT_DB : Math.min(0, 60 * Math.log10(position));

  let track: HTMLElement;
  let grabbed = $state(false);
  let from = { y: 0, position: 0 };

  const position = $derived(toPosition(db));

  function move(next: number) {
    onchange(toDb(Math.min(1, Math.max(0, next))));
  }

  function onPointerDown(event: PointerEvent) {
    event.stopPropagation(); // not a swipe between pages
    track.setPointerCapture(event.pointerId);
    grabbed = true;
    from = { y: event.clientY, position };
  }

  function onPointerMove(event: PointerEvent) {
    if (!grabbed) return;
    move(from.position + (from.y - event.clientY) / track.clientHeight);
  }

  function release(event: PointerEvent) {
    event.stopPropagation();
    grabbed = false;
  }

  function onKeydown(event: KeyboardEvent) {
    const step = { ArrowUp: 0.02, ArrowDown: -0.02, PageUp: 0.1, PageDown: -0.1 }[event.key];
    if (step === undefined) return;
    event.preventDefault();
    event.stopPropagation();
    move(position + step);
  }
</script>

<div
  class="fader"
  class:grabbed
  class:dimmed
  bind:this={track}
  role="slider"
  tabindex="0"
  aria-orientation="vertical"
  aria-label="Volume {label}"
  aria-valuemin={-60}
  aria-valuemax={0}
  aria-valuenow={Math.round(Math.max(-60, db))}
  aria-valuetext={db <= SILENT_DB ? 'silence' : `${db.toFixed(1)} dB`}
  onpointerdown={onPointerDown}
  onpointermove={onPointerMove}
  onpointerup={release}
  onpointercancel={release}
  onkeydown={onKeydown}
>
  <div class="slot"></div>
  <!-- The cap travels over the track minus its own height. -->
  <div class="cap" style="bottom: calc({position} * (100% - 34px))"><span></span></div>
</div>

<style>
  .fader {
    position: relative;
    width: 60px;
    height: 100%;
    cursor: grab;
    touch-action: none;
    /* Scale marks, level with the travel of the cap. */
    background: repeating-linear-gradient(180deg, var(--scale) 0 1px, transparent 1px 10%) 50% 17px /
      46px calc(100% - 34px) no-repeat;
  }

  .slot {
    position: absolute;
    inset: 4px auto;
    left: 50%;
    width: 6px;
    margin-left: -3px;
    border-radius: 3px;
    background: var(--well);
  }

  .cap {
    position: absolute;
    left: 6px;
    right: 6px;
    display: grid;
    place-items: center;
    height: 34px;
    border-radius: 5px;
    background: linear-gradient(180deg, var(--cap-top), var(--cap-bottom));
    box-shadow:
      0 4px 8px rgb(0 0 0 / 0.45),
      inset 0 1px 0 rgb(255 255 255 / 0.25);
  }

  .cap span {
    width: 32px;
    height: 2px;
    background: var(--amber);
  }

  .grabbed {
    cursor: grabbing;
  }

  .grabbed .cap span {
    height: 4px;
  }

  .dimmed .cap span {
    background: var(--live);
  }
</style>
