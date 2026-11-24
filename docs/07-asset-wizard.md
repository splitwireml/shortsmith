# Feature: step-by-step character and setting maker

Owner's request (2026-11-25): "a multi stage kind of interface for a character/scene where it's
not overloading with so many options, and once you select a few then it cycles next."

Today `AssetEditor.svelte` shows every text box and all three Make cards on one page. Replace it
with a guided flow: **one small question per screen, answered by tapping a few choices**, then
it moves on. Frontend only — the API in `docs/05-assets.md` is unchanged: the choices are
turned into the same text fields (`role`, `description`, `appearance_prompt`, `style_prompt`,
`voice_prompt`, `voice_gender`, `voice_language`) the server already takes.

## How a screen behaves

- Top: "Step 3 of 7" with a thin progress bar and the step's short question as the heading
  ("What are they like?"). A **Back** link on every step after the first.
- At most **8 choice chips** per screen, big tap targets, plus a last chip **"Something else…"**
  that opens a one-line text box. Under the chips, optional: "Add your own words" (collapsed).
- **Pick one** questions move on by themselves ~300 ms after the tap (the chip shows as chosen
  first, so the tap is visible). This is the "cycles next".
- **Pick up to N** questions (N shown: "Pick up to 3") show **Next** once at least one is picked,
  and move on by themselves when the N-th is picked. A **Skip** link where the step is optional.
- Make steps (picture, voice): a summary of the choices in one sentence, **Make the picture**
  (price hint as today), then the result with two buttons: **Looks good →** (next step) and
  **Make again**. Under it, collapsed: "Fine-tune the words" — the exact text that will be sent,
  editable (prefilled from the choices, or from the saved prompt when no choices were made in
  this visit). Editing it is how power users keep full control.
- Keyboard: chips are buttons; Enter on Next; focus moves to the new heading on each step.
  Respect `prefers-reduced-motion` (no slide, just swap). Usable at 375 px.

## Character steps

1. **Name and role** — name (text, required) + role, pick one: Narrator, Hero, Sidekick, Expert,
   Villain, Comic relief, Mascot, Something else. → `role`. Moves on after the role tap once a
   name is filled; until then the role chip waits for the name.
2. **What are they like?** — pick up to 3: Kind, Curious, Brave, Funny, Calm, Energetic, Grumpy,
   Wise. → `description` ("Kind, curious and funny." + own words).
3. **What are they?** — pick one: Person, Animal, Robot, Creature, Something else ("a red fox").
4. **How old do they look?** — pick one: Child, Teen, Young adult, Grown-up, Older.
5. **Looks** — pick up to 3: Short hair, Long hair, Curly hair, Glasses, Freckles, Beard, Hat,
   Big eyes. → steps 3–5 compose `appearance_prompt`. Then the **appearance picture** make
   screen (required: "Make the picture" — a character is ready once it has one).
6. **Outfit and style** (optional, Skip) — pick one: Casual, Smart, Sporty, Uniform, Fantasy,
   Futuristic, Traditional; then pick up to 2 colours (8 colour chips with swatches). →
   `style_prompt`, then the style picture make screen.
7. **Voice** (optional, Skip) — four quick picks on one step each, auto-advancing: gender
   (Female, Male, No preference → `voice_gender`), age (Young, Adult, Older), sound (pick up to 2:
   Warm, Bright, Deep, Soft, Raspy, Crisp), pace (Calm, Lively, Fast); then language (the existing
   list, default English US) on the voice make screen. → `voice_prompt` ("A warm, bright adult
   female voice, lively pace."), then make + listen + Looks good / Make again.
8. **Done** — the character card: picture(s), voice player, state line (from `assetStateLine`),
   "Used in new videos" switch, buttons **Back to the recipe** and **Add another character**.

The step counter counts the main steps (1–8 above); the voice's quick picks are sub-steps of 7
("Step 7 of 8 · Voice 2 of 4").

## Setting steps

1. **Name and kind of place** — name + pick one: Indoors, City street, Nature, Beach, Fantasy
   world, Space, Underwater, Something else.
2. **Time and light** — pick one: Dawn, Daytime, Sunset, Night.
3. **Mood** — pick up to 2: Cozy, Peaceful, Busy, Mysterious, Eerie, Bright and cheerful, Rainy,
   Snowy. → steps 1–3 compose `description` and `appearance_prompt`.
4. **Make the look picture** (required).
5. **Done** — same card, "Add another setting".

## Opening an existing character or setting

Opens on **Done** (its card). Each part on the card has **Change** → jumps to that part's first
step with nothing picked, and the make screen's "Fine-tune the words" holds the saved prompt
until new choices replace it. Nothing is overwritten until a Make or Next saves it. Delete stays
on the Done card (with `confirm()`).

## Saving

- The asset is created when step 1 is left (name + role/kind) — the current `ensureSaved` rule:
  POST the first time, PUT after. Every Next / auto-advance saves the composed words (quietly;
  an error shows above the chips and stays on the step). A Make saves first, as today.
- Leaving midway keeps a partly made character (not ready until its picture exists); the
  recipe page card already says "Not ready".
- Choices themselves are not stored, only the words they produce. `# ponytail:` reopening shows
  the saved words, not the chips; store picks if the owner asks.

## Code

- `frontend/src/lib/assetSteps.ts` — plain data: the steps per kind (id, question, `pick: 'one'
  | number`, options, optional, which field they feed) and **pure** functions:
  `composeCharacter(picks)`, `composeSetting(picks)` → the `AssetInput` text fields;
  `nextStep(kind, current, picks)` → step id (skips, sub-steps, done). No Svelte in this file.
- `frontend/src/lib/assetSteps.test.ts` — compose sentences for a full and a sparse set of picks
  ("Something else" text included, empty picks give empty strings, never "undefined"); the step
  order, skipping style and voice, the voice sub-steps, and that the required picture step
  cannot be skipped.
- `AssetWizard.svelte` (the frame: progress, heading, Back/Next/Skip, auto-advance timer —
  cancelled on Back or a second tap) + `ChoiceChips.svelte` (pick one / pick up to N, "Something
  else" box). Reuse `PicturePart.svelte` and `VoicePart.svelte` for the make screens.
  `AssetEditor.svelte` is replaced; keep each file under ~250 lines.
- Routes stay the same (`/pipelines/[id]/assets/new?kind=…`, `/pipelines/[id]/assets/[assetId]`).
- Help article "Characters and settings" (`backend/app/help_articles.json`): update its text to
  the step-by-step flow and mention "Fine-tune the words".
- Use the Svelte skills (`svelte-code-writer`, `svelte-core-bestpractices`) and keep the app's
  existing look — this is a flow change, not a new visual style.

## Gate and review

`pnpm check && pnpm build` and vitest. The reviewer walks it in practice mode in Chrome on a side
port (`tests/practice_server.py`, `PRACTICE_PORT=8486`): make a full character (all steps), a
character skipping outfit and voice, a setting, then reopen one and change its voice. Report
anything that feels like too many options at once, a step that moves on too soon, or a dead end.

## Execution — for the manager

One sprint, **W1**, same loop and workers as `docs/03-execution.md` and CLAUDE.md (tester
`opus-xhigh` → coder `wonder-full-max` → reviewer `sol62-xhigh`, one fix round). Scope:
`frontend/` + `backend/app/help_articles.json`. Commit locally `W1: <what>`, never push. No paid
calls. Decide, record decisions under "Manager decisions" here. Finish: 10-line "Done" note
here, then `hc send t5d "<5 lines>"`. Frontend only, so no restart is needed — `pnpm build`
swaps the page at once; say so.
