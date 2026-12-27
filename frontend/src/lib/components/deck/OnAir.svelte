<script lang="ts">
  /** Tally lights: live and recording, with their running time. */
  import { obs, timecode } from '$lib/stores/obs.svelte';

  const stream = $derived(obs.state.stream);
  const record = $derived(obs.state.record);
</script>

{#if record.active}
  <div class="light console rec" title="Enregistrement">
    {#if record.paused}
      <i class="ph ph-pause" aria-hidden="true"></i>
    {:else}
      <span class="dot"></span>
    {/if}
    REC {timecode(obs.recordMs)}
  </div>
{/if}
{#if stream.active}
  <div class="light console air" title="Stream en direct">
    <span class="dot tally"></span>
    {stream.reconnecting ? 'Reconnexion' : `On air ${timecode(obs.streamMs)}`}
  </div>
{/if}

<style>
  .light {
    display: flex;
    flex: none;
    align-items: center;
    gap: 9px;
    height: 38px;
    padding: 0 12px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 0.05em;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .rec {
    color: var(--live-text);
  }

  .air {
    border-color: var(--live);
    background: var(--live-soft);
    color: var(--live-text);
  }

  .dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--live);
  }

  .air .dot {
    box-shadow: 0 0 10px var(--live);
  }
</style>
