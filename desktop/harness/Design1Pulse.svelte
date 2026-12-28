<script lang="ts">
  /** DESIGN-1 D: the Sidebar with its two counts driven by buttons (count-pulse, on in every build since DESIGN-1b). */
  import Sidebar from '../src/lib/shell/Sidebar.svelte'
  let coach = $state(2)
  let friends = $state(0)
</script>

<div class="wrap">
  <Sidebar active="home" showOpenings={true} showFriends={true} friendsCount={friends} coachCount={coach} onnav={() => {}} onsearch={() => {}} />
  <div class="ctl">
    <button type="button" data-testid="coach-up" onclick={() => (coach += 1)}>Coach +1</button>
    <button type="button" data-testid="coach-zero" onclick={() => (coach = 0)}>Coach 0</button>
    <button type="button" data-testid="friends-up" onclick={() => (friends += 1)}>Friends +1</button>
  </div>
</div>

<style>
  .wrap {
    display: flex;
    height: 100vh;
    background: var(--bg);
  }
  .ctl {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 24px;
  }
</style>
