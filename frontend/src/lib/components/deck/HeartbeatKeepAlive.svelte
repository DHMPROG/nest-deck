<script lang="ts">
  /**
   * Google drops a cast session after ~10 minutes of an "idle" page. Reloading
   * just under that window keeps the Deck on screen indefinitely — this is the
   * `ha-catt-fix` trick, embedded rather than pulled in as a dependency.
   *
   * Renders nothing.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/services/api';

  interface Props {
    /** Minutes between reloads. Must stay below Google's 10-minute timeout. */
    minutes?: number;
    /** Set false in the Editor's live-preview iframe. */
    enabled?: boolean;
  }

  let { minutes = 9, enabled = true }: Props = $props();

  /**
   * Reload only when the server answers: reloading while the PC is off would
   * swap a working (cached) Deck for the browser's error page, for good.
   */
  async function reloadIfReachable() {
    try {
      await api.health();
      location.reload();
    } catch {
      /* server unreachable: keep the current page on screen */
    }
  }

  /** Never pull the page from under a finger: a fader may be moving. */
  const QUIET_MS = 8_000;
  /** ...but stay clear of the timeout, whatever happens. */
  const LATEST_MS = 40_000;

  onMount(() => {
    if (!enabled) return;
    let lastTouch = 0;
    const touched = () => (lastTouch = Date.now());
    window.addEventListener('pointerdown', touched, true);
    window.addEventListener('pointerup', touched, true);

    let due = Date.now() + minutes * 60 * 1000;
    const timer = setInterval(() => {
      const late = Date.now() - due;
      if (late < 0) return;
      if (Date.now() - lastTouch < QUIET_MS && late < LATEST_MS) return;
      due = Date.now() + minutes * 60 * 1000;
      void reloadIfReachable();
    }, 2000);

    return () => {
      clearInterval(timer);
      window.removeEventListener('pointerdown', touched, true);
      window.removeEventListener('pointerup', touched, true);
    };
  });
</script>
