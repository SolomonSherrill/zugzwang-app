<script lang="ts">
  /** Settings → Friends (MinimalSettings.html, its Friends section; rulings A2, C2, H3, L4): the handle,
   *  the recovery code (hidden until Show), sharing, Appear offline, Chat in friend games, the Privacy
   *  policy and the Terms of use, and Delete account. Delete is red, as its confirmation is (ruling S4,
   *  2026-11-21: destructive buttons are red; replaces FRIENDS-1's plain button). */
  import Button from '../ui/Button.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import Switch from '../friends/Switch.svelte'
  import LegalDialog from '../friends/LegalDialog.svelte'
  import { friendsApi } from '../friends/friendsApi'
  import { errorText, friendsState, refreshStatus } from '../friends/friendsState.svelte'
  import { tick } from 'svelte'
  import { escCloses, focusFirstButton, focusLastButton } from './confirm'

  let code = $state<string | null>(null)
  let error = $state<string | null>(null)
  let legal = $state<'privacy' | 'terms' | null>(null)
  let confirming = $state(false)
  let deleting = $state(false)
  const st = $derived(friendsState.status)
  let delRow: HTMLDivElement | undefined = $state()
  let pair: HTMLSpanElement | undefined = $state()

  async function ask() {
    confirming = true
    await tick()
    focusLastButton(pair)
  }
  async function keep() {
    if (deleting) return
    confirming = false
    await tick()
    focusFirstButton(delRow)
  }

  $effect(() => {
    if (!friendsState.status) void refreshStatus()
  })
  async function toggleCode() {
    if (code) return void (code = null)
    error = null
    try {
      code = (await friendsApi.recoveryCode()).code
    } catch (e) {
      error = errorText(e)
    }
  }
  async function set(p: { chatEnabled?: boolean }) {
    error = null
    try {
      friendsState.status = await friendsApi.setSettings(p)
    } catch (e) {
      error = errorText(e)
    }
  }
  async function offline(on: boolean) {
    error = null
    try {
      await friendsApi.appearOffline(on)
      await refreshStatus()
    } catch (e) {
      error = errorText(e)
    }
  }
  async function del() {
    deleting = true
    error = null
    try {
      await friendsApi.deleteAccount()
      confirming = false
      code = null
      friendsState.list = null
      await refreshStatus()
    } catch (e) {
      error = errorText(e)
    } finally {
      deleting = false
    }
  }
</script>

<div class="friends">
  {#if !st && friendsState.error}
    <!-- UX-1 C settings#5: a status that could not be read is said, with a way to ask again (it stayed on "Opening…") -->
    <EmptyState tone="error" sentence="Your Friends account could not be read." sub={friendsState.error} action={{ label: 'Try again', run: () => void refreshStatus() }} />
  {:else if !st}
    <!-- UX-2 B (the read's 57): until the status says signed in or out, a neutral skeleton (the signed-out state's
         sentence, two lines at this width, and its links row, each as tall as its line will be) in place of the visible "Opening…", which stays as
         the words a screen reader hears -->
    <div class="skel" data-testid="skeleton" data-section="friends" role="status" aria-busy="true" aria-label="Opening…">
      <p class="quiet"><Placeholder w="100%" /><Placeholder w="40%" /></p>
      <div class="links"><Placeholder w="180px" /></div>
    </div>
  {:else if !st.signedIn}
    <p class="quiet">No Friends account on this computer. Make one, or bring yours back with its recovery code, on the Friends screen.</p>
    <div class="links">
      <button type="button" class="link" onclick={() => (legal = 'privacy')}>Privacy policy</button>
      <button type="button" class="link" onclick={() => (legal = 'terms')}>Terms of use</button>
    </div>
  {:else}
    <div class="kv"><span class="k">Handle</span><span>{st.handle}</span><span></span></div>
    <div class="kv">
      <span class="k">Recovery code</span>
      {#if code}<span class="code">{code}</span>{:else}<span class="dots" role="img" aria-label="Hidden">••••-••••-••••-••••-••••</span>{/if}
      <Button size="sm" onclick={toggleCode}>{code ? 'Hide' : 'Show'}</Button>
    </div>
    <!-- BETA-6 (FRIENDS.md ruling SG1): "Share the games you play in Zugzwang" is hidden until a screen shows
         shared games; its stored value is kept, unused -->
    <Switch checked={st.settings.appearOffline} label="Appear offline" sub="Friends see you as offline and can't challenge you." onchange={offline} />
    <Switch
      checked={st.settings.chatEnabled}
      label="Chat in friend games"
      sub="Off: you don't see or send messages, and friends see that your chat is off. Messages are never saved: they're deleted when the game ends."
      onchange={(v) => set({ chatEnabled: v })}
    />
    <div class="links">
      <button type="button" class="link" onclick={() => (legal = 'privacy')}>Privacy policy</button>
      <button type="button" class="link" onclick={() => (legal = 'terms')}>Terms of use</button>
    </div>
    <div class="del" bind:this={delRow}>
      <span
        ><span class="block">Delete account</span><span class="sub">Removes your handle, friends and requests from the server. Your games stay on this computer.</span></span
      >
      {#if confirming}
        <span class="pair" bind:this={pair} use:escCloses={keep}>
          <Button variant="danger" disabled={deleting} onclick={del}>{deleting ? 'Deleting…' : 'Delete it'}</Button>
          <Button variant="quiet" disabled={deleting} onclick={keep}>Keep it</Button>
        </span>
      {:else}
        <Button variant="danger" onclick={ask}>Delete account</Button>
      {/if}
    </div>
  {/if}
  {#if error}<p class="err" role="alert">{error}</p>{/if}
</div>
{#if legal}<LegalDialog doc={legal} onclose={() => (legal = null)} />{/if}

<style>
  .friends {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: var(--space-5); /* UX-2 B (58): 14 px → 16 px, as Board and play's and Review's rows */
  }
  .skel {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .kv {
    display: grid;
    grid-template-columns: 140px minmax(0, 1fr) auto;
    align-items: center;
    gap: var(--space-4);
  }
  .k {
    color: var(--text-2);
  }
  .dots {
    color: var(--text-3);
    letter-spacing: 0.1em;
  }
  .code {
    user-select: all;
    letter-spacing: 0.04em;
    overflow-wrap: anywhere;
  }
  .links {
    display: flex;
    align-items: center;
    gap: var(--space-5);
    font: var(--secondary);
  }
  .link {
    background: none;
    border: 0;
    padding: 0;
    color: var(--yours);                         /* OPEN-6 E: text links */
    text-decoration: underline;
    font: inherit;
    cursor: pointer;
  }
  /* UX-1 C settings#10: the hover other text links have (FlagThis, Insights' patterns), and the focus ring (--focus) */
  .link:hover {
    color: var(--text);
  }
  .link:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .del {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    padding-top: var(--space-4);
    border-top: 1px solid var(--divider);
  }
  .block {
    display: block;
  }
  .sub,
  .quiet {
    color: var(--text-3);
    font: var(--secondary);
  }
  .quiet {
    margin: 0;
  }
  .pair {
    display: flex;
    gap: var(--space-2);
    flex: none;
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-D): the confirmation fades in, as the other sections' (role="alertdialog") */
  }
  .err {
    margin: 0;
    color: var(--loss);
    font: var(--secondary);
  }
</style>
