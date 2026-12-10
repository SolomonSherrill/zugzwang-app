<script lang="ts">
  import { initial } from './friendsModel'
  interface Props {
    handle: string
    size?: number
    /** null: no presence dot */
    online?: boolean | null
  }
  let { handle, size = 28, online = null }: Props = $props()
  const dot = $derived(size >= 40 ? 11 : 9)
</script>

<!-- UX-2 (66, friends#22): the initials on the type scale, 15 px (--heading's size) at 40 px and over, 12 px (--secondary's) below; were 16 / 12 / 11 -->
<span class="av" class:big={size >= 40} aria-hidden="true" style:width="{size}px" style:height="{size}px"
  >{initial(handle)}{#if online !== null}<span class="dot" class:on={online} style:width="{dot}px" style:height="{dot}px"></span>{/if}</span
>

<style>
  .av {
    position: relative;
    flex: none;
    border-radius: var(--radius-round);
    background: var(--selected);
    color: var(--text);
    font: var(--secondary);
    font-weight: 600;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .av.big {
    font: var(--heading);
  }
  .dot {
    position: absolute;
    right: -1px;
    bottom: -1px;
    border-radius: var(--radius-round);
    background: var(--disabled);
    box-shadow: 0 0 0 2px var(--bg);
  }
  .dot.on {
    background: var(--win);
  }
</style>
