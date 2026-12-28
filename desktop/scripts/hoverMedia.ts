/**
 * DESIGN-1 (DS-D, his list: "on touch, pressed states (not hover)"): every :hover rule applies only where the pointer can hover,
 * inside @media (hover: hover). A phone's tap leaves no hover look stuck on what was tapped; it shows the press (app.css's :active)
 * instead. A mouse is unchanged. A rule whose selector list mixes hover and other states is split: the other selectors stay where
 * they were, the hover ones move into the media query right after (so the cascade keeps its order). Used by vite.config.ts and
 * vite.harness.config.ts; the website and the desktop app both go through it.
 */
import type { AtRule as AtRuleT, Plugin, Rule } from 'postcss'

const HOVER_MEDIA = /\(\s*hover\s*:\s*hover\s*\)/

export function hoverOnlyWhereHover(): Plugin {
  return {
    postcssPlugin: 'design1-hover-only-where-hover',
    Once(root, { AtRule }) {
      const rules: Rule[] = []
      root.walkRules((rule) => {
        if (!rule.selector.includes(':hover')) return
        for (let p = rule.parent; p; p = p.parent as typeof p) {
          if (p.type === 'atrule' && ((p as AtRuleT).name.endsWith('keyframes') || ((p as AtRuleT).name === 'media' && HOVER_MEDIA.test((p as AtRuleT).params)))) return
        }
        rules.push(rule)
      })
      for (const rule of rules) {
        const hover = rule.selectors.filter((s) => s.includes(':hover'))
        const rest = rule.selectors.filter((s) => !s.includes(':hover'))
        const media = new AtRule({ name: 'media', params: '(hover: hover)' })
        media.append(rule.clone({ selectors: hover }))
        if (rest.length) {
          rule.selectors = rest
          rule.after(media)
        } else {
          rule.replaceWith(media)
        }
      }
    },
  }
}
hoverOnlyWhereHover.postcss = true as const
