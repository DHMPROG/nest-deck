<script lang="ts">
  /** "OBS" in the editor's top bar: is it connected, and what is it doing. */
  import ObsConnection from './ObsConnection.svelte';
  import { obs } from '$lib/stores/obs.svelte';

  interface Props {
    open: boolean;
    importing: boolean;
    onimport: () => void;
  }

  let { open = $bindable(), importing, onimport }: Props = $props();

  const live = $derived(obs.state);
</script>

<div class="wrap">
  <button type="button" class="trigger" onclick={() => (open = !open)} aria-expanded={open}>
    <span class="led" class:up={live.connected} class:air={live.stream.active}></span>
    OBS
  </button>

  {#if open}
    <div class="sheet">
      <ObsConnection />

      {#if live.connected}
        <dl>
          <div><dt>Scène à l’antenne</dt><dd>{live.scene ?? '—'}</dd></div>
          <div><dt>Scènes</dt><dd>{live.scenes.length}</dd></div>
          <div><dt>Sources audio</dt><dd>{live.inputs.length}</dd></div>
        </dl>
        <button type="button" class="import" onclick={onimport} disabled={importing}>
          <i class="ph ph-film-slate" aria-hidden="true"></i>
          {importing ? 'Import en cours…' : `Importer mes ${live.scenes.length} scènes`}
        </button>
        <p>
          Un bouton par scène, sur une page « Scènes OBS ». Relance l’import après avoir ajouté des
          scènes : seules les nouvelles sont créées, tes boutons ne bougent pas.
        </p>
      {/if}
    </div>
  {/if}
</div>

<style>
  .wrap {
    position: relative;
  }

  .trigger {
    display: flex;
    align-items: center;
    gap: 8px;
    height: 40px;
    padding: 0 12px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 500;
  }
  .trigger:hover {
    background: var(--hover);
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
  .led.air {
    background: var(--live);
    box-shadow: 0 0 8px var(--live);
  }

  .sheet {
    position: absolute;
    top: 46px;
    right: 0;
    z-index: 40;
    display: flex;
    flex-direction: column;
    gap: 12px;
    width: 400px;
    padding: 14px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface);
    box-shadow: var(--overlay-shadow);
  }

  dl div {
    display: flex;
    justify-content: space-between;
    padding: 5px 2px;
    font-size: 15px;
  }
  dt,
  p {
    color: var(--muted);
  }

  .import {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    height: 44px;
    border-radius: 8px;
    background: var(--amber);
    font-size: 16px;
    font-weight: 600;
    color: var(--on-amber);
  }
  .import:disabled {
    opacity: 0.6;
  }

  p {
    font-size: 14px;
    line-height: 1.45;
  }
</style>
