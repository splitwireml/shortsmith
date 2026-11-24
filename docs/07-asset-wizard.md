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

## Manager decisions

### W1 — written before the tester starts (tester and coder build against this)

**`frontend/src/lib/assetSteps.ts` — the contract.** Plain data + pure functions, no Svelte.

```ts
export type Picks = Record<string, string[]>; // by screen id, in the order tapped
export type Words = Record<string, string>;   // "Add your own words", by screen id

export interface Screen {
	id: string;
	step: number;               // main step, 1-based: "Step 3 of 8"
	sub?: number;               // voice quick picks only: 1–4 → "Voice 2 of 4"
	question: string;           // the heading
	pick?: 'one' | number;      // choice screens; a number is "Pick up to N"
	options?: string[];         // chip labels, without "Something else…"
	make?: 'appearance' | 'style' | 'voice'; // make screens
	optional: boolean;          // shows Skip in a new character or setting
	feeds: (keyof AssetInput)[]; // the fields this screen's answer goes into
}
export const SCREENS: Record<AssetKind, Screen[]>; // in order, last is 'done'
export function composeCharacter(picks: Picks, words?: Words): {
	role: string; description: string; appearance_prompt: string;
	style_prompt: string; voice_prompt: string; voice_gender: string };
export function composeSetting(picks: Picks, words?: Words): {
	description: string; appearance_prompt: string };
export function nextStep(kind: AssetKind, current: string, picks: Picks): string;
```

- **Screen ids, in order.** Character: `name-role`(1) `traits`(2) `what`(3) `age`(4) `looks`(5)
  `appearance-picture`(5) `outfit`(6) `colours`(6) `style-picture`(6) `voice-gender`(7, sub 1)
  `voice-age`(7, sub 2) `voice-sound`(7, sub 3) `voice-pace`(7, sub 4) `voice-make`(7) `done`(8).
  Setting: `name-place`(1) `light`(2) `mood`(3) `look-picture`(4) `done`(5).
- **Optional (Skip):** `outfit`, `colours`, `style-picture`, `voice-gender`, `voice-make`. Never the
  picture steps `appearance-picture` / `look-picture`, nor any other screen.
- **`nextStep`:** the next screen in `SCREENS` order, except: leaving `outfit` with no outfit picked
  → `voice-gender` (outfit and style skipped); leaving `voice-gender` with nothing picked → `done`
  (voice skipped). `done` → `done`. "No preference" is a pick, so it does not skip the voice.
  Nothing else depends on picks: an unanswered `looks` still leads to `appearance-picture`.
- **Picks hold words, not markers.** A "Something else…" answer is stored as the words typed
  (trimmed); the label "Something else…" itself never appears in `picks`; empty typed text is no
  answer. Every choice screen has "Something else…" except `voice-gender` (its values map to a fixed
  API field). "Add your own words" (a collapsed `<details>`) is only on `traits` and `mood` — the two
  fields with no make screen to fine-tune; picture and voice words are fine-tuned on their make screen.
- **Sentences.** Inside a sentence a chip becomes its phrase below (otherwise its label in lower
  case); typed words are used as typed. Lists read "a, b and c". The field's first letter is
  capitalised; it ends with "." (own words are appended after a space, as typed). A field with
  nothing chosen is `''` — never "undefined", never a lone ".".
  - `role` = the role label as shown ("Narrator") or the typed words.
  - `description` = traits list + own words → "Kind, curious and funny. Loves old books."
  - `appearance_prompt` = `{what} who looks {age}, with {looks}.`, each part left out when empty;
    no what → "someone". Phrases: Person "a person", Animal "an animal", Robot "a robot",
    Creature "a creature"; Child "very young", Teen "teenage", Young adult "young", Grown-up
    "grown-up", Older "older"; Beard "a beard", Hat "a hat".
    → "An animal who looks grown-up, with big eyes and a hat." / "A red fox who looks very young."
  - `style_prompt` = `{outfit} in {colours}.`; no outfit → "clothes". Phrases: Uniform "a uniform",
    the other outfits "{label} clothes" ("sporty clothes"). Colours: Red, Orange, Yellow, Green,
    Blue, Purple, Black, White (CSS colour names, so the swatch is the label).
    → "Sporty clothes in red and blue." / "A uniform." / "Clothes in green."
  - `voice_prompt` = `A {sounds, joined ", "} {age} {gender} voice, {pace} pace.`, parts left out
    when empty, "An" before a vowel; "No preference" adds no word; nothing but "No preference" →
    `''`. → "A warm, bright adult female voice, lively pace." / "An older voice." /
    "A voice, fast pace."
  - `voice_gender` = Female → `female`, Male → `male`, otherwise `''`.
  - Setting `description` and `appearance_prompt` are the same text:
    `{place} {light}. {Moods}. {own words}` → "A city street at sunset. Cozy and mysterious."
    Place phrases: Indoors "indoors", City street "a city street", Nature "out in nature", Beach
    "a beach", Fantasy world "a fantasy world", Space "outer space", Underwater "underwater"; no
    place → "a place". Light phrases: Dawn "at dawn", Daytime "in daylight", Sunset "at sunset",
    Night "at night"; typed light follows a comma ("A beach, golden hour.").

**Saving (wizard).** A save writes only the fields fed by screens answered in this visit
(`Screen.feeds`), composed from this visit's picks — so changing the voice never touches the
pictures' words. The name is saved whenever step 1 is left. After the first save (POST) the address
becomes the asset's with `replaceState`, so a reload opens its card; "Add another" must start a
fresh wizard (the new-asset page is keyed by recipe and kind: the same key does not remount).

**Change visits.** Change walks that part's screens in order and returns to the card after the
part's last screen. While changing, every choice screen also shows **Skip** ("keep what is saved"),
so "make the picture again with the same words" (a practice picture made real) is Change → Skip
→ … → Make. If any question of the part is answered, the part's words are rebuilt from this visit's
answers alone (choices are not stored) — Fine-tune shows them before anything is made. Parts:
character "Who they are" (steps 1–2), "Picture" (3–5), "Outfit and style" (6), "Voice" (7);
setting "The place" (1–4). Back on a part's first screen returns to the card.

**Screens.** Answered (a pick, or own words) → **Next** shows; a tap that completes the answer
(pick one, or the N-th of N) also moves on by itself after ~300 ms. A "Something else…" tap never
moves on by itself (type, then Enter or Next). Step 1 waits for the name. The make screen's
"Looks good →" shows only once its result exists; the required picture has no Skip.

**Files.** `AssetWizard.svelte`, `ChoiceChips.svelte`, a card component for Done if the wizard
nears 250 lines; `PicturePart.svelte` / `VoicePart.svelte` are reshaped for the make screens (they
have no other users; the voice's gender select goes — gender is a chip now); `AssetEditor.svelte`
is deleted. The "Character voices" help article describes the old voice card, so it is updated too.
- Answers to the tester's open points (not tested, the coder follows them): parts are left out
  literally, so no age → "A robot, with glasses." and a setting with only a mood → "A place. Eerie.";
  every field's first letter is capitalised, typed role included ("Narrator fox"); own words are
  appended as typed, no "." added; `look-picture` makes the `appearance` aspect.

### W1 — review round (replaces "Saving (wizard)" above where they differ)
- **Make saves the words it makes from.** Next / auto-advance saves the name and the planner's
  words (`role`, `description`) only. The words for a picture or the voice (`appearance_prompt`,
  `style_prompt`, `voice_prompt`, `voice_gender`, `voice_language`) are composed into the make
  screen's box when a screen feeding them is left with an answer, and are saved only by that
  screen's Make. So saved words always match what was made (review: fine-tuned words were reverted
  by a later Next; a changed voice could be accepted without being made). Leaving before Make keeps
  the name, role and description, not the picture words — three taps to redo.
- **Make screen buttons**, under the summary and above the result (no tall "No picture yet" box
  there): no result yet → **Make the picture / voice** (+ Skip where optional); a result made from
  the words now in the box → **Looks good →** (primary) and **Make again**; a result, but the words
  changed in this visit → **Make the new picture / voice** (primary) and **Keep the current one →**,
  which moves on and drops the new words. No dead end, no paying twice by accident.
- **"Something else…"** is disabled like the other chips once the limit is reached, unless it
  already holds an answer. Focus also moves to the Done card's heading and to the first heading
  after loading. A "has been made" notice is cleared when the screen changes.
- **Headings are short questions:** "Who is this character?", "What do they wear?", "Which
  colours?", "A female or male voice?", "What is this place?", "When is it?", "What does it feel
  like?", "Make the picture of this place"; the others stay. The help articles say a single choice
  moves on by itself, "Pick up to N" needs Next (or the N-th pick), and your own words need Enter or
  Next.
- Each option list is written once and used by both `SCREENS` and the sentence functions.

### W1 — close
- `AssetWizard.svelte` is about 390 lines (the flow, its saves and the Make calls, each a small
  named function). Declined review finding: dropping the `WizardStep.svelte` pass-through would make
  the wizard about 480 lines. Next split if it grows: move the Make calls into the make screens.
- No slide animation: screens swap, so `prefers-reduced-motion` needs nothing extra.
- The save rule lives in component state, so the pure vitest file does not cover it; it was checked
  in the practice walk-throughs (fine-tuned words survive later steps; changed voice words must be
  made or the current voice kept).
- "Add another" opens `/assets/new?kind=…&fresh=<id>`; the page key includes `fresh`, so a blank
  wizard mounts even though the route is the same.

## Done (2026-11-25)
- Works in tests and practice mode: one small question per screen with chips, "Something else…"
  and (traits, mood) own words; auto-advance after ~300 ms, Back, Skip on optional steps, "Step 7 of
  8 · Voice 2 of 4"; make screens with the words in one sentence, Make / Looks good / Make again /
  Keep the current one and "Fine-tune the words"; an existing one opens on its card with Change per
  part, "Used in new videos" and Delete. API unchanged: choices become the same text fields.
- Gates: `pnpm check` 0 errors, `pnpm build` ok, vitest 43 passed (12 new), backend 112 passed. No
  paid or network calls. Review: 9 findings, 8 fixed, 1 declined (file size, above).
- Frontend only: `pnpm build` already swapped the owner's running page on 8484; no restart needed.
- Not done (`ponytail`): choices are not stored, so reopening shows the saved words, not the chips.
