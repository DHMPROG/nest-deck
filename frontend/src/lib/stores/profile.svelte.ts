/**
 * Deck state: the active profile, its pages, and the 15 slots of the current
 * page. This is the single place that talks to the API for the Deck view.
 *
 * Everything is fetched once, every page's tiles included, then only refetched
 * when the backend announces a change over SSE. Switching pages reads the
 * cache, so the Deck keeps working (and shows no error) while the PC is off;
 * when the stream comes back, one full reload catches up on what was missed.
 */

import { api, ApiError } from '$lib/services/api';
import { subscribeToEvents } from '$lib/services/sse';
import { obs } from '$lib/stores/obs.svelte';
import type { Page, Profile, TileSlot } from '$lib/types';

/**
 * Which page is on screen, for the life of the tab. The Deck reloads itself
 * every 9 minutes to stay on the Hub; it must come back to the same place.
 */
const VIEW_KEY = 'nest-deck-view';

class DeckState {
  profiles = $state<Profile[]>([]);
  profile = $state<Profile | null>(null);
  pages = $state<Page[]>([]);
  pageIndex = $state(0);
  slots = $state<TileSlot[]>([]);
  /** The mixer sits after the last page, as one more tab. */
  mixer = $state(false);

  online = $state(false);
  loading = $state(true);
  error = $state<string | null>(null);
  /** +1 when moving to a later page, -1 when going back. Drives the slide. */
  direction = $state(1);

  activePage = $derived<Page | null>(this.pages[this.pageIndex] ?? null);
  filledCount = $derived(this.slots.filter((s) => s.tile).length);

  /**
   * Depth of in-flight local mutations. The backend broadcasts every write,
   * including our own, so while this is non-zero we ignore incoming events —
   * otherwise a drag would fight the echo of its own PATCH.
   */
  #localWrites = 0;

  /** Slots of every page of the profile, by page id. */
  #tiles = new Map<string, TileSlot[]>();
  /** Set when the stream dropped: the next open must catch up. */
  #missedEvents = false;
  #restored = false;

  #fail(cause: unknown) {
    // An unreachable backend is a state, not an error: the status dot shows it
    // and the cached deck stays usable.
    if (cause instanceof ApiError && cause.status === 0) {
      this.online = false;
      return;
    }
    this.error = cause instanceof ApiError ? cause.message : String(cause);
  }

  /** Run a local write with live updates suppressed until its echo passes. */
  async #write<T>(run: () => Promise<T>): Promise<T | undefined> {
    this.#localWrites++;
    try {
      return await run();
    } catch (cause) {
      this.#fail(cause);
      return undefined;
    } finally {
      setTimeout(() => this.#localWrites--, 250);
    }
  }

  /**
   * Subscribe to backend mutations so an edit made in the Editor shows up here
   * without a reload. Returns an unsubscribe function.
   */
  connectLive(): () => void {
    return subscribeToEvents({
      onopen: () => {
        this.online = true;
        this.error = null;
        void obs.refresh();
        if (this.#missedEvents) {
          this.#missedEvents = false;
          void this.load();
        }
      },
      onerror: () => {
        this.online = false;
        this.#missedEvents = true;
      },

      tile_updated: ({ page_id }) => {
        if (this.#localWrites > 0) return;
        // Off-screen pages too, so switching to them later needs no fetch.
        void this.refreshTiles(page_id);
      },

      // Not suppressed during local writes: these refetch names and order, not
      // the grid a drag is moving, and dropping them would lose an Editor
      // change made at the same moment.
      page_updated: () => void this.reloadPages(),

      profile_updated: () => void this.reloadProfiles(),

      profile_activated: () => {
        // A different profile took over: reload everything.
        this.pageIndex = 0;
        this.mixer = false;
        void this.load();
      },

      action_updated: () => {
        if (this.#localWrites > 0) return;
        // Tiles inline their action, so a renamed or retyped action changes
        // what is on screen even though no tile row was touched.
        void this.#loadAllTiles();
      },

      obs_state: (state) => obs.apply(state)
    });
  }

  /** Refresh page metadata (names, colours, order) without losing the slot. */
  async reloadPages() {
    if (!this.profile) return;
    try {
      const current = this.activePage?.id;
      this.pages = await api.listPages(this.profile.id);
      const index = this.pages.findIndex((p) => p.id === current);
      this.pageIndex = index >= 0 ? index : Math.min(this.pageIndex, this.pages.length - 1);
      // A page may have been added, resized or removed: refetch them all.
      await this.#loadAllTiles();
    } catch (cause) {
      this.#fail(cause);
    }
  }

  async reloadProfiles() {
    try {
      this.profiles = await api.listProfiles();
      this.profile =
        this.profiles.find((p) => p.id === this.profile?.id) ?? this.profile;
    } catch (cause) {
      this.#fail(cause);
    }
  }

  async load() {
    this.loading = true;
    try {
      this.profiles = await api.listProfiles();
      this.profile = this.profiles.find((p) => p.active) ?? this.profiles[0] ?? null;
      if (!this.profile) {
        this.online = true;
        this.error = 'no profile on the backend';
        return;
      }
      this.pages = await api.listPages(this.profile.id);
      this.#restoreView();
      this.pageIndex = Math.min(this.pageIndex, Math.max(this.pages.length - 1, 0));
      await this.#loadAllTiles();
      this.online = true;
      this.error = null;
    } catch (cause) {
      this.#fail(cause);
    } finally {
      this.loading = false;
    }
  }

  #restoreView() {
    if (this.#restored) return;
    this.#restored = true;
    try {
      const saved = JSON.parse(sessionStorage.getItem(VIEW_KEY) ?? '{}');
      this.pageIndex = Math.max(0, this.pages.findIndex((p) => p.id === saved.page));
      this.mixer = saved.mixer === true;
    } catch {
      /* no storage: start on the first page */
    }
  }

  #saveView() {
    try {
      sessionStorage.setItem(
        VIEW_KEY,
        JSON.stringify({ page: this.activePage?.id, mixer: this.mixer })
      );
    } catch {
      /* no storage: nothing to come back to */
    }
  }

  /** Fetch every page's slots in one go; the cache then serves page changes. */
  async #loadAllTiles() {
    const lists = await Promise.all(this.pages.map((p) => api.listTiles(p.id)));
    this.#tiles = new Map(this.pages.map((p, i) => [p.id, lists[i]]));
    this.slots = this.#tiles.get(this.activePage?.id ?? '') ?? [];
  }

  /** Refetch one page (the active one by default) and update the cache. */
  async refreshTiles(pageId = this.activePage?.id) {
    if (!pageId) {
      this.slots = [];
      return;
    }
    try {
      const slots = await api.listTiles(pageId);
      this.#tiles.set(pageId, slots);
      if (pageId === this.activePage?.id) this.slots = slots;
      this.online = true;
      this.error = null;
    } catch (cause) {
      this.#fail(cause);
    }
  }

  openMixer() {
    this.direction = 1;
    this.mixer = true;
    this.#saveView();
  }

  async goToPage(index: number) {
    if (index < 0 || index >= this.pages.length) return;
    if (index === this.pageIndex && !this.mixer) return;
    this.direction = index > this.pageIndex && !this.mixer ? 1 : -1;
    this.mixer = false;
    this.pageIndex = index;
    this.#saveView();
    const cached = this.#tiles.get(this.pages[index].id);
    if (cached) this.slots = cached;
    else await this.refreshTiles();
  }

  async nextPage() {
    if (this.mixer) return;
    if (this.pageIndex >= this.pages.length - 1) this.openMixer();
    else await this.goToPage(this.pageIndex + 1);
  }

  async previousPage() {
    await this.goToPage(this.mixer ? this.pages.length - 1 : this.pageIndex - 1);
  }

  /**
   * Swap the contents of two slots. A single PATCH is enough: the backend
   * swaps atomically when the destination is occupied, and performs a plain
   * move when it is free.
   */
  async swapSlots(fromIndex: number, toIndex: number) {
    const from = this.slots[fromIndex];
    const to = this.slots[toIndex];
    if (!from || !to || fromIndex === toIndex) return;
    if (!from.tile && !to.tile) return;

    // Optimistic: exchange the payloads, keeping each slot's own row/col.
    const next = [...this.slots];
    next[fromIndex] = { ...from, tile: to.tile };
    next[toIndex] = { ...to, tile: from.tile };
    this.slots = next;

    const mover = from.tile ?? to.tile!;
    const target = from.tile ? { row: to.row, col: to.col } : { row: from.row, col: from.col };

    await this.#write(() => api.updateTile(mover.id, target));
    // The server is authoritative — reconcile either way.
    await this.refreshTiles();
  }

  /** Empty a slot (edit mode). */
  async clearTile(tileId: string) {
    await this.#write(() => api.clearTile(tileId));
    await this.refreshTiles();
  }

  /** Drop an action onto an empty slot. */
  async placeAction(row: number, col: number, actionId: string) {
    const page = this.activePage;
    if (!page) return;
    await this.#write(() =>
      api.placeTile({ page_id: page.id, row, col, action_id: actionId })
    );
    await this.refreshTiles();
  }

  async renamePage(pageId: string, name: string) {
    const trimmed = name.trim();
    if (!trimmed) return;
    const updated = await this.#write(() => api.updatePage(pageId, { name: trimmed }));
    if (updated) this.pages = this.pages.map((p) => (p.id === pageId ? updated : p));
  }

  async activateProfile(profileId: string) {
    try {
      await api.activateProfile(profileId);
      this.pageIndex = 0;
      await this.load();
    } catch (cause) {
      this.#fail(cause);
    }
  }
}

export const deck = new DeckState();
