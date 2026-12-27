<script lang="ts">
  import { deck } from '$lib/stores/profile.svelte';
  import { categoryPalette } from '$lib/theme';

  const LONG_PRESS_MS = 500;

  /** Past four pages the icons go, so the names still fit on the panel. */
  const crowded = $derived(deck.pages.length > 4);

  let nav: HTMLElement;

  // More pages than the bar can hold: keep the active tab in sight.
  $effect(() => {
    void [deck.pageIndex, deck.mixer, deck.pages.length];
    nav
      .querySelector('[aria-current="page"]')
      ?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
  });

  let renamingId = $state<string | null>(null);
  let draft = $state('');
  let holdTimer: ReturnType<typeof setTimeout> | null = null;

  function startHold(pageId: string, name: string) {
    holdTimer = setTimeout(() => {
      holdTimer = null;
      renamingId = pageId;
      draft = name;
    }, LONG_PRESS_MS);
  }

  function endHold(index: number) {
    // A long press opens the rename field instead of switching page.
    const wasHolding = holdTimer !== null;
    if (holdTimer) clearTimeout(holdTimer);
    holdTimer = null;
    if (wasHolding) void deck.goToPage(index);
  }

  function cancelHold() {
    if (holdTimer) clearTimeout(holdTimer);
    holdTimer = null;
  }

  async function commit() {
    if (!renamingId) return;
    const id = renamingId;
    renamingId = null;
    await deck.renamePage(id, draft);
  }

  function onKey(event: KeyboardEvent) {
    if (event.key === 'Enter') void commit();
    if (event.key === 'Escape') renamingId = null;
  }
</script>

<nav bind:this={nav} aria-label="Pages">
  {#each deck.pages as page, index (page.id)}
    {@const isActive = index === deck.pageIndex && !deck.mixer}
    {#if renamingId === page.id}
      <!-- svelte-ignore a11y_autofocus -->
      <input
        class="console"
        bind:value={draft}
        onblur={commit}
        onkeydown={onKey}
        autofocus
        aria-label="Renommer la page"
      />
    {:else}
      <button
        type="button"
        class="tab console"
        class:active={isActive}
        style="--led: {categoryPalette(page.color).accent}"
        aria-current={isActive ? 'page' : undefined}
        onpointerdown={() => startHold(page.id, page.name)}
        onpointerup={() => endHold(index)}
        onpointerleave={cancelHold}
        onpointercancel={cancelHold}
      >
        {#if !crowded}
          <i class="ph ph-{page.icon} text-lg" aria-hidden="true"></i>
        {/if}
        <span>{page.name}</span>
      </button>
    {/if}
  {/each}

  <span class="rule" aria-hidden="true"></span>
  <button
    type="button"
    class="tab console"
    class:active={deck.mixer}
    style="--led: var(--amber)"
    aria-current={deck.mixer ? 'page' : undefined}
    onpointerup={() => deck.openMixer()}
  >
    <i class="ph ph-sliders text-lg" aria-hidden="true"></i>
    <span>Audio</span>
  </button>
</nav>

<style>
  nav {
    display: flex;
    gap: 4px;
    min-width: 0;
    padding: 4px;
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-sunken);
  }

  .tab {
    position: relative;
    display: flex;
    flex: none;
    align-items: center;
    gap: 8px;
    height: 44px;
    padding: 0 14px;
    border-radius: 7px;
    font-size: 13px;
    font-weight: 500;
    white-space: nowrap;
    color: var(--muted);
  }

  /* The page's own colour, as the tab's pilot light. */
  .tab::after {
    content: '';
    position: absolute;
    right: 14px;
    bottom: 5px;
    left: 14px;
    height: 2px;
    border-radius: 1px;
    background: var(--led);
    opacity: 0.35;
  }

  .tab.active {
    background: linear-gradient(180deg, var(--key-top), var(--key-bottom));
    box-shadow: inset 0 1px 0 var(--key-edge);
    font-weight: 600;
    color: var(--amber);
  }
  .tab.active::after {
    opacity: 1;
  }

  input {
    width: 150px;
    height: 44px;
    padding: 0 12px;
    border: 1px solid var(--amber);
    border-radius: 7px;
    background: var(--surface);
    font-size: 13px;
  }

  .rule {
    flex: none;
    width: 1px;
    margin: 8px 2px;
    background: var(--border);
  }
</style>
