<script lang="ts">
  /**
   * A segmented level meter: green, amber from -20 dB, red from -9 dB.
   *
   * The lights are painted once and a shutter slides over them, so a level
   * change is a single transform — cheap enough for ten a second on the Hub.
   */
  import { FLOOR_DB } from '$lib/stores/obs.svelte';

  interface Props {
    db: number;
    vertical?: boolean;
  }

  let { db, vertical = false }: Props = $props();

  const dark = $derived(Math.min(1, Math.max(0, db / FLOOR_DB)));
</script>

<div class="meter" class:vertical aria-hidden="true">
  <div class="shutter" style="transform: scale{vertical ? 'Y' : 'X'}({dark})"></div>
  <div class="gaps"></div>
</div>

<style>
  .meter {
    position: relative;
    width: 100%;
    height: 8px;
    overflow: hidden;
    border-radius: 2px;
    background: linear-gradient(
      90deg,
      var(--meter-ok) 0 66%,
      var(--meter-hot) 66% 85%,
      var(--meter-clip) 85%
    );
  }

  .shutter {
    position: absolute;
    inset: 0;
    background: var(--well);
    opacity: 0.88;
    transform-origin: right;
    transition: transform 110ms linear;
  }

  .gaps {
    position: absolute;
    inset: 0;
    background: repeating-linear-gradient(90deg, transparent 0 5px, var(--well) 5px 7px);
  }

  .vertical {
    width: 9px;
    height: 100%;
    background: linear-gradient(
      0deg,
      var(--meter-ok) 0 66%,
      var(--meter-hot) 66% 85%,
      var(--meter-clip) 85%
    );
  }

  .vertical .shutter {
    transform-origin: top;
  }

  .vertical .gaps {
    background: repeating-linear-gradient(0deg, transparent 0 5px, var(--well) 5px 7px);
  }
</style>
