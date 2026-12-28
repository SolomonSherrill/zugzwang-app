<script lang="ts">
  /** The Friends screen (FRIENDS-1 C): whichever of its states applies, in order: not available in
   *  this build or on this computer, sign up (or recover), the recovery code once after sign-up, the
   *  friends list. */
  import { onMount } from 'svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import FriendsList from './FriendsList.svelte'
  import RecoveryView from './RecoveryView.svelte'
  import SignupView from './SignupView.svelte'
  import { friendsApi, type Linked } from './friendsApi'
  import { errorText, friendsState, refreshList, refreshStatus } from './friendsState.svelte'

  interface Props {
    onopen: (handle: string) => void
    now?: number
  }
  let { onopen, now }: Props = $props()
  let linked = $state<Linked[] | null>(null)
  let meError = $state<string | null>(null)

  async function loadMe() {
    try {
      linked = (await friendsApi.me()).linked
      meError = null
    } catch (e) {
      meError = errorText(e)
    }
  }
  async function start(again = false) {
    const s = (!again && friendsState.status) || (await refreshStatus())
    if (s?.signedIn) {
      await Promise.all([refreshList(), loadMe()])
    }
  }
  onMount(() => start())
  const st = $derived(friendsState.status)
  async function done() {
    friendsState.recoveryCode = null
    await Promise.all([refreshList(), loadMe()])
  }
</script>

<div class="screen">
  <header>
    <h1>Friends</h1>
    {#if st?.signedIn && st.handle}<span class="mine">Your handle <span class="h">{st.handle}</span></span>{/if}
  </header>
  {#if !st}
    <!-- UX-1 C (friends#15): Try again, as the error below has -->
    <div class="pad">
      <EmptyState
        sentence={friendsState.error ? 'Friends could not start.' : 'Opening Friends…'}
        sub={friendsState.error}
        tone={friendsState.error ? 'error' : 'quiet'}
        action={friendsState.error ? { label: 'Try again', run: () => void start(true) } : null}
      />
    </div>
  {:else if !st.enabled}
    <div class="pad"><EmptyState sentence="Friends is not in this build of Zugzwang yet." /></div>
  {:else if !st.configured}
    <div class="pad"><EmptyState sentence="Friends needs its server, which is not set up for this copy of Zugzwang yet." /></div>
  {:else if !st.keystore.available}
    <div class="pad"><EmptyState sentence="This computer has no keychain Zugzwang can keep a Friends key in." sub="Friends keeps your key in the macOS Keychain or the Windows Credential Manager, never in its own files." /></div>
  {:else if friendsState.recoveryCode}
    <RecoveryView code={friendsState.recoveryCode} oncontinue={done} />
  {:else if !st.signedIn}
    <SignupView />
  {:else if friendsState.list || !friendsState.error}
    <!-- UX-2 (64, friends#28): while the list loads (list null), the list's own layout empty, "Opening your friends…" kept for a
         screen reader, not a sentence box; one instance throughout, so a handle typed meanwhile stays -->
    <FriendsList list={friendsState.list} {linked} {onopen} onlinked={loadMe} {now} />
    {#if meError}<p class="err">{meError}</p>{/if}
  {:else}
    <div class="pad">
      <EmptyState sentence="Could not reach the Friends server." sub={friendsState.error} tone="error" action={{ label: 'Try again', run: () => void refreshList() }} />
    </div>
  {/if}
</div>

<style>
  .screen {
    display: flex;
    flex-direction: column;
    min-height: 100%;
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  header {
    height: var(--header-height);
    box-sizing: border-box;
    flex: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    padding: 0 var(--space-5) 0 var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .mine {
    color: var(--text-3);
    font: var(--secondary);
  }
  .h {
    color: var(--text);
  }
  .pad {
    padding: var(--space-6) var(--space-8);
  }
  .err {
    margin: 0 var(--space-8);
    color: var(--loss);
    font: var(--secondary);
  }
</style>
