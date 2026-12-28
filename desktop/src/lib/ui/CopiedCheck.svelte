<!-- DESIGN-1 (DS-D, his list: "Copy turning to a check"): the check drawn before "Copied" wherever a copy succeeds. It pops in once
     (app.css .d1-pop; none under reduced motion) and carries no text, so the label still reads "Copied". -->
<svg class="ck d1-pop" width="12" height="12" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" /></svg>

<style>
  .ck {
    display: inline-block;
    vertical-align: -1px;
    margin-right: var(--space-1);
    flex: none;
  }
</style>
