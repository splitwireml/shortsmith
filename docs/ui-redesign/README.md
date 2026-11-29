# UI redesign — references

Everything a builder needs to look at for `docs/12-ui-redesign.md`. Nothing in this folder is
app code and nothing here is imported by the app.

```
mockups/     41 screens and states. Each has a .png (what it looks like, 2x) and a
             .html (the same screen as one self-contained page: open it in a browser,
             or read it for exact sizes, colours and wording)
reference/   tokens.css  the design tokens, ready to move into frontend/src/app.css
             icons.md    every icon, by name, with its SVG paths
fonts/       the seven font files to copy into frontend/static/fonts/, and their licences
```

## How to read a mockup

- **The .png is the picture; the .html is the measurements.** Styles in the .html are written
  inline on every element so each value can be read off directly. The build does not use
  inline styles: map each value to its token in `reference/tokens.css`.
- **All titles, money and viewer numbers are sample data.** They are consistent across
  screens (the same nine videos and three recipes everywhere) but they are not real.
- **Square brackets mean "the real value goes here"**: `[YOUR CHANNEL]`, `[VERSION]`.
- **Hatched coloured blocks are placeholders** for the video player, thumbnails, start and end
  pictures and character pictures. The build shows the real media from `/api/media/…`.
- Links between the .html files work, so the set can be clicked through. Tabs and steps do
  not switch inside a .html file: each tab or step is its own file.
- The mockups show the laptop layout at 1440 px only. Phone rules are in the plan, section
  "Small screens".
- Where a mockup and the plan disagree, **the plan wins**. Known differences are listed in the
  plan under "Where the build differs from the mockups".

## Screens

| Screen | Route | Mockup files (`mockups/…`) |
|---|---|---|
| Home | `/` | `home` |
| Videos | `/videos` | `videos` |
| Video, waiting for approval | `/videos/[id]` | `video-review--decide`, `--plan-and-scenes`, `--cost`, `--your-feedback` |
| Video, published | `/videos/[id]` | `video-published--viewer-numbers`, `--plan-and-scenes`, `--cost`, `--your-feedback` |
| Recipes | `/pipelines` | `recipes` |
| One recipe | `/pipelines/[id]` | `recipe` |
| Create or change a recipe | `/pipelines/new`, `/pipelines/[id]/edit` | `recipe-new--1-start`, `--2-the-idea`, `--3-look-and-sound`, `--4-length-and-quality`, `--5-schedule-and-publishing` |
| Character and setting maker | `/pipelines/[id]/assets/new`, `…/assets/[assetId]` | `character-wizard--1-who` … `--8-done` (eight files) |
| Analytics (new page) | `/analytics` | `analytics` |
| Money spent | `/costs` | `money-spent` |
| Lessons | `/insights` | `lessons` |
| Settings | `/settings` | `settings--money-and-practice`, `--youtube`, `--api-keys`, `--storage`, `--advanced`, `--app-updates` |
| Settings, AI models (docs/15; replaces `--advanced`) | `/settings?tab=advanced` | `settings--ai-models`, `settings--ai-models--picker`, `settings--ai-models--price` (these three use token names in a `<style>` block instead of inline styles) |
| Setup guide | `/setup` | `setup-guide--1-check`, `--2-connect-youtube`, `--3-first-recipe`, `--4-budget`, `--5-practice-video` |
| Make a video (dialog) | opened from the sidebar on any page | `make-video-popover` |
| Help (drawer) | opened from the sidebar or the `?` key | `help-drawer` |

The sidebar, page header, cards, badges, buttons, tabs and step tracks are the same on every
screen; `home`, `videos` and `settings--money-and-practice` between them show all of them.

## Source

The mockups were designed on a Claude design canvas named "Shortsmith redesign" in the
owner's account, and exported from it on 2026-11-29. If the canvas changes later, these files
do not: re-export, or treat this folder as the agreed design.
