<script lang="ts">
  /**
   * Deck kiosk view — 1280x800, no scroll, touch only.
   *
   * Header (84px) · grid or mixer (flex) · status bar (60px).
   */
  import { onMount, onDestroy } from 'svelte';
  import { fade } from 'svelte/transition';
  import HeartbeatKeepAlive from '$lib/components/deck/HeartbeatKeepAlive.svelte';
  import Mixer from '$lib/components/deck/Mixer.svelte';
  import OnAir from '$lib/components/deck/OnAir.svelte';
  import PageTabs from '$lib/components/deck/PageTabs.svelte';
  import StatusBar from '$lib/components/deck/StatusBar.svelte';
  import TileGrid from '$lib/components/deck/TileGrid.svelte';
  import { editMode } from '$lib/stores/editMode.svelte';
  import { obs } from '$lib/stores/obs.svelte';
  import { deck } from '$lib/stores/profile.svelte';

  let clock = $state(formatTime(new Date()));
  let showProfiles = $state(false);

  function formatTime(date: Date): string {
    return date.toLocaleTimeString('fr-FR', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false
    });
  }

  let timer: ReturnType<typeof setInterval>;

  let disconnectLive: (() => void) | null = null;
  let stopClocks: (() => void) | null = null;

  onMount(() => {
    timer = setInterval(() => (clock = formatTime(new Date())), 1000);
    void deck.load();
    // Live sync: an edit in the Editor lands here without a reload.
    disconnectLive = deck.connectLive();
    stopClocks = obs.connect();
  });

  onDestroy(() => {
    clearInterval(timer);
    disconnectLive?.();
    stopClocks?.();
  });

  /**
   * Tapping genuinely empty space leaves wiggle mode (iOS behaviour).
   *
   * `pointerup` bubbles, so we must ignore releases that land on a tile or any
   * control — otherwise the very release that ends the 500ms long press would
   * turn edit mode straight back off.
   */
  function onBackgroundPointerUp(event: PointerEvent) {
    if (!editMode.active) return;
    const target = event.target as HTMLElement | null;
    if (target?.closest('button, a, input')) return;
    editMode.exit();
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key === 'Escape') editMode.exit();
    if (event.key === 'ArrowRight') void deck.nextPage();
    if (event.key === 'ArrowLeft') void deck.previousPage();
  }
</script>

<svelte:head><title>Nest Deck</title></svelte:head>
<svelte:window onkeydown={onKeydown} />

<HeartbeatKeepAlive />

<!-- Tapping the background leaves wiggle mode; Escape does the same for
     keyboard users, so this handler is a touch convenience only. -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="kiosk flex h-screen w-screen flex-col overflow-hidden"
  onpointerup={onBackgroundPointerUp}
>
  <!-- Header --------------------------------------------------------------- -->
  <header class="flex h-21 shrink-0 items-center gap-5 px-page">
    <div class="relative shrink-0">
      <button
        type="button"
        class="console flex h-11 max-w-60 items-center gap-3 text-[15px] font-semibold"
        onpointerup={(e) => {
          e.stopPropagation();
          showProfiles = !showProfiles;
        }}
        aria-haspopup="menu"
        aria-expanded={showProfiles}
      >
        <span class="size-2.5 shrink-0 rounded-[2px] bg-signal-amber"></span>
        <span class="truncate">{deck.profile?.name ?? 'Nest Deck'}</span>
        <i class="ph ph-caret-down text-app-muted" aria-hidden="true"></i>
      </button>

      {#if showProfiles}
        <ul
          class="absolute top-13 left-0 z-20 flex min-w-60 flex-col gap-1 rounded-container border border-app-border bg-app-surface p-2 shadow-hover"
          transition:fade={{ duration: 120 }}
          role="menu"
        >
          {#each deck.profiles as candidate (candidate.id)}
            <li>
              <button
                type="button"
                class="flex h-12 w-full items-center gap-3 rounded-xl px-3 text-left text-body {candidate.active
                  ? 'bg-signal-amber-soft text-signal-amber'
                  : ''}"
                onpointerup={(e) => {
                  e.stopPropagation();
                  showProfiles = false;
                  if (!candidate.active) void deck.activateProfile(candidate.id);
                }}
                role="menuitem"
              >
                <i class="ph ph-{candidate.icon}" aria-hidden="true"></i>
                <span class="truncate">{candidate.name}</span>
                {#if candidate.active}
                  <i class="ph ph-check ml-auto" aria-hidden="true"></i>
                {/if}
              </button>
            </li>
          {/each}
        </ul>
      {/if}
    </div>

    <div class="flex min-w-0 flex-1 justify-center"><PageTabs /></div>

    <div class="flex shrink-0 items-center gap-3">
      {#if editMode.active}
        <!-- Save and leave wiggle mode. -->
        <button
          type="button"
          class="console flex h-11 items-center gap-2 rounded-pill bg-signal-amber px-4 text-[13px] font-semibold text-signal-on-amber"
          onpointerup={(e) => {
            e.stopPropagation();
            editMode.exit();
          }}
        >
          <i class="ph ph-check" aria-hidden="true"></i>
          <span>Terminé</span>
        </button>
      {:else}
        <OnAir />
        <span class="font-mono text-[22px] font-medium tabular-nums">{clock}</span>
      {/if}
    </div>
  </header>

  <!-- Grid or mixer -------------------------------------------------------- -->
  {#if deck.mixer}
    <Mixer />
  {:else}
    <TileGrid />
  {/if}

  <!-- Status bar ------------------------------------------------------------ -->
  <StatusBar />
</div>
