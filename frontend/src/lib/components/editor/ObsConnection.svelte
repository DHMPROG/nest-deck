<script lang="ts">
  /**
   * Where OBS is and whether it answers: status line, address and password.
   * Shared by the OBS panel and the settings of an OBS button.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/services/api';
  import { tokens } from '$lib/theme';
  import type { ObsState } from '$lib/types';

  interface Props {
    /** OBS answered (or failed to): scenes, sources and audio inputs. */
    onstate?: (state: ObsState) => void;
  }

  let { onstate }: Props = $props();

  let obs = $state<ObsState | null>(null);
  let loading = $state(false);
  let showSettings = $state(false);
  let obsUrl = $state('');
  let obsPassword = $state('');
  let passwordSet = $state(false);

  const online = $derived(obs?.connected === true);

  async function refresh() {
    loading = true;
    try {
      obs = await api.obsState();
    } catch {
      obs = { connected: false, address: '', scenes: [], audio_inputs: [], error: 'backend injoignable' };
    } finally {
      loading = false;
    }
    onstate?.(obs);
    // Open the connection settings straight away when there is nothing to pick from.
    if (!obs.connected) showSettings = true;
  }

  async function saveConnection() {
    const body: { obs_url: string; obs_password?: string } = { obs_url: obsUrl.trim() };
    // An empty field keeps the stored password rather than wiping it.
    if (obsPassword) body.obs_password = obsPassword;
    try {
      const s = await api.setSettings(body);
      passwordSet = s.obs_password_set;
      obsPassword = '';
    } catch {
      /* the refresh below reports the problem */
    }
    await refresh();
    if (obs?.connected) showSettings = false;
  }

  async function forgetPassword() {
    const s = await api.setSettings({ obs_password: '' });
    passwordSet = s.obs_password_set;
    await refresh();
  }

  onMount(() => {
    void refresh();
    void api.getSettings().then((s) => {
      obsUrl = s.obs_url ?? '';
      passwordSet = s.obs_password_set;
    });
  });
</script>

<div class="status">
  <span
    class="dot"
    style="background: {online
      ? tokens.signal.ok
      : loading
        ? tokens.signal.muted
        : tokens.signal.live}"
  ></span>
  <span class="status-text">
    {#if loading && !obs}
      Connexion à OBS…
    {:else if online}
      OBS {obs?.version ?? ''} connecté · {obs?.address}
    {:else}
      OBS injoignable{obs?.error ? ` — ${obs.error}` : ''}
    {/if}
  </span>
  <button type="button" class="mini" onclick={refresh} disabled={loading} title="Actualiser">
    <i class="ph ph-arrows-clockwise" class:spin={loading} aria-hidden="true"></i>
  </button>
  <button
    type="button"
    class="mini"
    onclick={() => (showSettings = !showSettings)}
    aria-expanded={showSettings}
    title="Réglages de connexion"
  >
    <i class="ph ph-gear-six" aria-hidden="true"></i>
  </button>
</div>

{#if showSettings}
  <div class="panel">
    <div class="row">
      <label class="field">
        <span>Adresse</span>
        <input bind:value={obsUrl} placeholder="ws://localhost:4455" />
      </label>
      <label class="field">
        <span>Mot de passe</span>
        <input
          type="password"
          bind:value={obsPassword}
          placeholder={passwordSet ? '•••••• (enregistré)' : 'Aucun'}
          autocomplete="off"
        />
      </label>
    </div>
    <small>
      Dans OBS : <b>Outils → Paramètres du serveur WebSocket</b>, cochez «&nbsp;Activer
      le serveur WebSocket&nbsp;». Le port et le mot de passe sont dans «&nbsp;Afficher les
      informations de connexion&nbsp;».
      {#if passwordSet}
        · <button type="button" class="link" onclick={forgetPassword}>oublier le mot de passe</button>
      {/if}
    </small>
    <button type="button" class="test" onclick={saveConnection} disabled={loading}>
      Enregistrer et tester
    </button>
  </div>
{/if}

<style>
  .status {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 8px 8px 12px;
    border-radius: 8px;
    background: var(--hover);
    font-size: 14px;
  }

  .dot {
    flex: none;
    width: 8px;
    height: 8px;
    border-radius: 999px;
  }

  .status-text {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mini {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: 6px;
    font-size: 16px;
  }

  .mini:hover {
    background: var(--surface);
  }

  .spin {
    animation: spin 0.8s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }

  .panel {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 14px;
    border-radius: 10px;
    background: var(--surface-sunken);
  }

  .row {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
    font-size: 14px;
    font-weight: 500;
  }

  .field input {
    min-width: 0;
    padding: 10px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 15px;
    font-weight: 400;
    background: var(--surface);
  }

  small {
    font-size: 14px;
    font-weight: 400;
    line-height: 1.45;
    color: var(--muted);
  }

  .link {
    text-decoration: underline;
  }

  .test {
    align-self: flex-start;
    height: 34px;
    padding: 0 14px;
    border-radius: 8px;
    background: var(--hover);
    font-size: 14px;
    font-weight: 600;
  }
</style>
