<script lang="ts">
  import { tileIcon, tileLabel } from '$lib/types';
  import type { TileSlot } from '$lib/types';

  interface Props {
    slot: TileSlot;
    onedit: (slot: TileSlot) => void;
    onremove: (slot: TileSlot) => void;
    onduplicate: (slot: TileSlot) => void;
    /** Open the action's own settings — what the button actually does. */
    onconfigure: (slot: TileSlot) => void;
    /** An action was dropped from the catalog onto this slot. */
    ondropaction: (slot: TileSlot, actionId: string) => void;
  }

  let { slot, onedit, onremove, onduplicate, onconfigure, ondropaction }: Props =
    $props();

  let menuOpen = $state(false);
  let dragOver = $state(false);

  function onDrop(event: DragEvent) {
    dragOver = false;
    const actionId = event.dataTransfer?.getData('text/action-id');
    if (actionId) {
      event.preventDefault();
      ondropaction(slot, actionId);
    }
  }

  function onDragOver(event: DragEvent) {
    // Only signal a drop target for catalog drags.
    if (!event.dataTransfer?.types.includes('text/action-id')) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'copy';
    dragOver = true;
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="cell"
  class:filled={slot.tile}
  class:drag-over={dragOver}
  ondragover={onDragOver}
  ondragleave={() => (dragOver = false)}
  ondrop={onDrop}
>
  {#if slot.tile}
    <button
      type="button"
      class="body"
      onclick={() => onedit(slot)}
      aria-label="Modifier {tileLabel(slot.tile)}"
    >
      <span class="led"></span>
      <i class="ph ph-{tileIcon(slot.tile)} icon" aria-hidden="true"></i>
      <span class="label">{tileLabel(slot.tile)}</span>
    </button>

    <div class="menu-wrap">
      <button
        type="button"
        class="menu-btn"
        onclick={() => (menuOpen = !menuOpen)}
        aria-expanded={menuOpen}
        aria-label="Options de la tuile"
      >
        <i class="ph ph-dots-three-vertical" aria-hidden="true"></i>
      </button>

      {#if menuOpen}
        <ul class="menu">
          <li>
            <button
              type="button"
              onclick={() => {
                menuOpen = false;
                onedit(slot);
              }}
            >
              <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier
            </button>
          </li>
          <li>
            <button
              type="button"
              onclick={() => {
                menuOpen = false;
                onconfigure(slot);
              }}
            >
              <i class="ph ph-sliders-horizontal" aria-hidden="true"></i>
              Configurer l’action
            </button>
          </li>
          <li>
            <button
              type="button"
              onclick={() => {
                menuOpen = false;
                onduplicate(slot);
              }}
            >
              <i class="ph ph-copy" aria-hidden="true"></i> Dupliquer
            </button>
          </li>
          <li>
            <button
              type="button"
              class="danger"
              onclick={() => {
                menuOpen = false;
                onremove(slot);
              }}
            >
              <i class="ph ph-trash" aria-hidden="true"></i> Retirer
            </button>
          </li>
        </ul>
      {/if}
    </div>
  {:else}
    <div class="placeholder">
      <i class="ph ph-plus text-3xl" aria-hidden="true"></i>
    </div>
  {/if}
</div>

<style>
  .cell {
    position: relative;
    display: grid;
    place-items: stretch;
    min-width: 0;
    min-height: 0;
    border-radius: 10px;
  }

  .cell:not(.filled) {
    border: 1px dashed var(--border);
  }

  .cell.drag-over {
    outline: 2px solid var(--amber);
    outline-offset: 2px;
  }

  /* The same key cap as on the Deck, at the editor's scale. */
  .body {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: flex-end;
    gap: 5px;
    width: 100%;
    height: 100%;
    padding: 9px 11px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: linear-gradient(180deg, var(--key-top), var(--key-bottom));
    box-shadow:
      inset 0 1px 0 var(--key-edge),
      var(--key-shadow);
    cursor: grab;
  }

  .led {
    width: 22px;
    height: 3px;
    margin-bottom: auto;
    border-radius: 2px;
    background: var(--led-off);
  }

  .icon {
    font-size: 26px;
    line-height: 1;
  }

  .label {
    font-size: 15px;
    font-weight: 600;
    text-align: left;
    max-width: 100%;
    line-height: 1.15;
    color: var(--text-strong);
    /* Wrap onto a second line rather than truncating with an ellipsis; clamp
       at two lines so a long label never pushes the icon around. */
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    overflow-wrap: anywhere;
  }

  .placeholder {
    display: grid;
    place-items: center;
    color: var(--muted);
    opacity: 0.4;
  }

  .menu-wrap {
    position: absolute;
    top: 4px;
    right: 4px;
  }

  .menu-btn {
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    border-radius: 8px;
    color: var(--text);
    opacity: 0.5;
  }

  .menu-btn:hover {
    opacity: 1;
    background: var(--hover);
  }

  .menu {
    position: absolute;
    top: 28px;
    right: 0;
    z-index: 10;
    display: flex;
    flex-direction: column;
    min-width: 150px;
    padding: 4px;
    border-radius: 14px;
    background: var(--surface);
    box-shadow: var(--overlay-shadow);
  }

  .menu button {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 8px 10px;
    border-radius: 10px;
    font-size: 14px;
    text-align: left;
    color: var(--text);
  }

  .menu button:hover {
    background: var(--hover);
  }

  .menu .danger {
    color: var(--live-text);
  }
</style>
