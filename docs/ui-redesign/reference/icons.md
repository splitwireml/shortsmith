# Icons used in the redesign

Reference for `frontend/src/lib/components/ui/Icon.svelte` (docs/12-ui-redesign.md, "Atoms").
No icon library: each icon is a few SVG path elements, drawn on a 24 × 24 grid.

Every icon is rendered the same way, so the wrapper is written once:

```html
<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
     stroke-width={weight} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  {@html paths}
</svg>
```

Default `size` is 18 and default `weight` is 1.8. Icons are decoration: the word beside them
carries the meaning, so they are always `aria-hidden`. A button that shows only an icon gets
an `aria-label`. `play` is the one filled icon (`fill="currentColor"`, no stroke).

| Name | Used for | Inner markup |
|---|---|---|
| `home` | Sidebar: Home | `<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>` |
| `recipes` | Sidebar: Recipes | `<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>` |
| `videos` | Sidebar: Videos | `<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m10 9 5 3-5 3z"/>` |
| `analytics` | Sidebar: Analytics | `<path d="M5 20V11"/><path d="M12 20V4"/><path d="M19 20v-6"/>` |
| `money` | Sidebar: Money spent | `<path d="M17 7H6a2 2 0 0 1 0-4h10v4"/><path d="M4 5v13a2 2 0 0 0 2 2h13a1 1 0 0 0 1-1V8a1 1 0 0 0-1-1h-2"/><path d="M16 13.5h.01"/>` |
| `lessons` | Sidebar: Lessons | `<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-4 10.5c.6.6 1 1.4 1 2.5h6c0-1.1.4-1.9 1-2.5A6 6 0 0 0 12 3z"/>` |
| `settings` | Sidebar: Settings | `<path d="M4 6h8"/><path d="M18 6h2"/><circle cx="15" cy="6" r="2.5"/><path d="M4 18h2"/><path d="M12 18h8"/><circle cx="9" cy="18" r="2.5"/><path d="M4 12h12"/>` |
| `help` | Sidebar: Help | `<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1.9-1.1 1.8"/><path d="M12 17h.01"/>` |
| `plus` | Make a video, New recipe, add a character | `<path d="M12 5v14M5 12h14"/>` (weight 2.2) |
| `check` | Done steps, ok badges, picked chips, Approve | `<path d="m5 12 5 5 9-10"/>` (weight 3 at 12px) |
| `x` | Close a dialog or drawer, Rejected badge | `<path d="m6 6 12 12M18 6 6 18"/>` |
| `alert` | Stopped badge | `<path d="M12 5v9"/><path d="M12 19h.01"/>` (weight 3.2 at 11px) |
| `warning` | Warning notice (over budget) | `<path d="M12 4 3 20h18z"/><path d="M12 10v4"/><path d="M12 17h.01"/>` |
| `redo` | "Made again once" note | `<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>` |
| `chevron-right` | Breadcrumb separator | `<path d="m9 6 6 6-6 6"/>` |
| `arrow-right` | Start picture → end picture in a scene row | `<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>` |
| `arrow-left` | Wizard Back | `<path d="M19 12H5"/><path d="m11 6-6 6 6 6"/>` |
| `search` | Search boxes | `<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>` |
| `trash` | Delete a lesson | `<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/>` |
| `thumb-up` | Feedback | `<path d="M7 11v9H4v-9z"/><path d="m7 11 4-7a2 2 0 0 1 2 2v4h5a2 2 0 0 1 2 2.3l-1 6a2 2 0 0 1-2 1.7H7"/>` |
| `thumb-down` | Feedback | `<path d="M7 13V4H4v9z"/><path d="m7 13 4 7a2 2 0 0 0 2-2v-4h5a2 2 0 0 0 2-2.3l-1-6A2 2 0 0 0 17 4H7"/>` |
| `play` | Player and thumbnail overlays, brand mark | `<path d="m8 5 12 7-12 7z"/>` (filled) |

The mockups write a check mark as the character ✓ in three places (step numbers, picked
chips). In the build these use the `check` icon: the bundled fonts do not contain that
character.
