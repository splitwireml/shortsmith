# Feature: start and end frames for every clip

Owner's request (2026-11-24): "our video generation techniques should employ first/last frame
generation as well." Builds on `docs/05-assets.md` (characters and settings). Facts:
`docs/research.md` §1 and §9.

## The idea

Before the clips, the app draws each clip's **start frame** and **end frame** as still pictures
(the image model, with the scene's characters, setting and the thumbnail as references). Each
clip is then made by the video model animating from its start frame to its end frame. When a
scene picks up exactly where the last one ended, its start frame **is** the previous scene's end
frame, so the two clips join without a jump. Pictures cost cents; the clips are the dollars, so
getting each clip right the first time is the point.

UI words: **"Start and end frames"**, recipe switch **"Smooth scenes"**.

## Rules from the API (research §9)

- Two frames + transition prompt: clip must be **3–10 s**. Over 10 s with two frames = invalid
  argument. One start frame alone works up to 15 s.
- Frames together with other reference pictures in one call: **UNCONFIRMED**. Total pictures
  per call ≤ 6. Describe each picture's role in plain words, no `<FIRST_FRAME>` tags, no `task`
  parameter (fallback only).

## Recipe

- `Pipeline.keyframes: bool = True` (column added in `db.init_db`, default 1 — existing recipes
  get it too: the owner asked for it as the technique, not an option to find).
- When on, `planner.clip_range` caps the longest clip at **10 s** (and the shortest at ≤10), so
  every clip can have both frames. Clip seconds cost the same; a recipe with 15 s clips simply
  gets more, shorter clips. The recipe form says so next to the clip length.
- Off = exactly today's behaviour.

## Planner

`Scene` gains `start_frame: str = ""`, `end_frame: str = ""`, `continues: bool = False`.
With keyframes on, the instructions add: describe the scene's first and last moment each as one
still picture (who is where, pose, framing, light — same characters and setting as the scene);
set `continues` when the scene picks up exactly where the previous one ended (no cut), in which
case `start_frame` may be empty. Scene 0 never continues (clamp). Off → the fields are not asked
for and stay empty. With keyframes off the prompt is byte-for-byte today's.

## Generating (`pipeline._generate`)

Order: thumbnail → **frames** → clips (each step skips what is already on disk, like today).

- Keys: `videos/{id}/frame_{index}_start.png`, `videos/{id}/frame_{index}_end.png`.
  A continuing scene has no start file: its start frame is the previous scene's end file.
- A frame is made when the recipe has keyframes on, the scene has that frame's description
  (or, for a continuing scene, the previous end frame exists), and the file is missing.
  One `media.generate_image` call per frame, prompt = style bible + the frame description +
  "In this picture: Mira (narrator fox), Old library", references = the scene's character
  appearance and style pictures, the setting's look, then the thumbnail (≤6, the same picker the
  clips use today — reuse it, do not write a second one).
- Cost: `Stage.frames` (new), video set, reason "Clip 2 of 4 — start frame". Budget check before
  generate adds missing frames × the image price.
- Clip call with frames: pictures in order = start frame, end frame (if any), then each scene
  character's **appearance** picture (≤2) for likeness. Nothing else: the frames already carry
  the setting and the look. Text: "Picture 1 is the first frame of this clip and picture 2 is
  its last frame: animate smoothly from the first to the last. Pictures 3–4 show Mira and Theo,
  so they keep their faces." then the prompt as today.
  - `clip.seconds > 10` (a plan made before this feature, or keyframes switched on after
    planning) → start frame only.
  - No frame files for the clip → today's reference call.
- Reviewer remakes a clip → frames stay, only the clip is made again (the frames are fine; the
  motion was not). Retry never redraws a frame on disk.
- **Re-planning** (`_plan`) deletes the video's old `frame_*` files with its old clips, so a new
  plan never animates the old pictures.
- Practice mode: frames are coloured PNGs ($0), the practice clip ignores them.
- `publish_as_is`, voice-over, retention: unchanged (frames live under `videos/{id}/` and are
  cleaned with the video's other media).

## API and frontend

- `GET /videos/{id}`: each clip also returns `start_frame` and `end_frame`: the media key of that
  frame file when it is on disk, else null (a continuing scene's `start_frame` is the previous
  end file's key). Same pattern as `clip.file`.
- Recipe form: a "Smooth scenes" switch with the help line "Draws a start and an end picture for
  every clip first, so scenes join smoothly and match your characters. Adds about 7 cents per
  clip. Clips are at most 10 seconds." When on, the clip-length control shows 10 as its top.
- Video page scene list: two small pictures (start → end) beside the clip player when present.
- Costs page: stage label "Start and end frames" (`frames`).
- Help: one article "Smooth scenes (start and end frames)"; keywords: frame, first frame, last
  frame, smooth, transition, jump, keyframe.
- The recipe form's cost estimate adds 2 pictures per clip when the switch is on.

## Tests (no network)

Backend, `backend/tests/test_keyframes.py`:
- keyframes on: `clip_range` never exceeds 10; off: unchanged.
- planner: off → prompt identical to before; on → frame instructions present; scene 0
  `continues` is cleared.
- generate in practice with a fake plan of 3 scenes (scene 2 continues): frame files made for
  0 start/end, 1 start/end, 2 end only (no 2 start); `frames` cost events, one per file; each
  clip call gets start then end frame first (scene 2's start = scene 1's end bytes), then ≤2
  character appearance pictures, nothing else; the text names the pictures' roles.
- clip of 12 s on a keyframes recipe → start frame only.
- keyframes off → no frame files, clip calls as before.
- retry after a failure mid-clips does not redraw frames; reviewer remake of clip 1 → no new
  frames, clip 1 called again with the same frames.
- re-plan deletes old frame files.
- `GET /videos/{id}` returns `start_frame` / `end_frame` keys (continuing scene points at the
  previous end).
Frontend: the estimate change in `estimate.ts` gets a vitest case.

## Out of scope
Extending a clip into the next with `previous_interaction_id` (30 s cap, sees only the last
10 s; separate clips stay simpler to retry); regenerating a single frame from the UI; using the
start frame as the YouTube thumbnail.

## Execution — for the manager

Same loop and workers as `docs/03-execution.md` and CLAUDE.md (tester `opus-xhigh` → coder
`wonder-full-max` → reviewer `sol62-xhigh`, one fix round, fresh workers per sprint, commit
locally `K<n>: <what>`, never push). Decide, record decisions under "Manager decisions" here.

**K1 backend and K2 frontend at the same time.** K1: `models.py, db.py, costs.py (stage only),
agents/planner.py, pipeline.py, api/videos.py, docs/02-architecture.md` (short edits). K2:
`frontend/` + `backend/app/help_articles.json`; reviewer walks it in practice mode after K1 is
committed (recipe switch → practice video → scene shows start/end pictures).

No paid calls. Finish: 10-line "Done" note here, then `hc send t5d "<5 lines>"`, including
"restart the app" (new column, new API fields).

## Manager decisions

### Before the tests (interfaces both K1 workers build against)
- The clip text is built in `media.generate_clip`, so `media.py` joins K1's files. It gains
  `frames: Sequence[bytes] = ()` — the start frame, then the end frame when there is one.
  With frames, `references` holds only the scene characters' appearance pictures (≤2), each
  labelled with the character's name. The text names each picture's role in plain words
  ("first frame", "last frame", the names) and does not call frames "reference pictures";
  without frames it is exactly today's text. Practice mode ignores both, as today.
- One helper in `pipeline.py` answers "which frame files does this clip have" (keys on disk, a
  continuing scene's start = the previous end key). The clip call and `GET /videos/{id}` both
  use it, like `clip_file_key`. Frame code stays in `pipeline.py` (the generate stage owns it),
  as small helpers outside `_generate`.
- A clip uses frames only when it has a start frame: no start (no description, or a continuing
  scene whose previous end file is missing) → today's reference call. Over 10 s → start only.
  Frames are drawn only while the recipe's switch is on; a clip uses whatever frame files are
  on disk (already paid for), even if the switch was turned off after they were drawn.
- Every described frame is drawn (an end frame may be the next scene's start). All missing
  frames are drawn before the first clip, clip order, start then end.
- Frame references = `_clip_references(...)` as is (bytes only, since `generate_image` takes bytes).
- Off: the planner's instructions and brief are byte-for-byte today's. The output schema
  still has the three new fields (one `Scene` model); they are cleared after the call when off.
- `_plan`'s up-front reserve does not add frames (cents; the generate check covers them).
- `tests/practice_server.py` (K1 coder): its scripted plan describes start and end frames and
  has one continuing scene, so the K2 walk-through shows pictures. `tests/fakes.PLAN` stays
  as it is, so existing engine tests draw no frames.
- The recipe form's estimate is priced by the server (`GET /costs/estimate`; the browser keeps
  no prices), so the frames part is K1's: the endpoint gains `clip_seconds` (default 15),
  `clip_buffer_pct` (default 10) and `keyframes` (default false = today's answer). With
  `keyframes=true` it adds 2 × `planner.clip_count_for(...)` (the capped range) × the image
  price per video. `api/costs.py` joins K1's files. K2's `fetchEstimate` sends the three from
  the form; its vitest checks they reach the query string.
- Answers to the K1 tester's questions: re-planning deletes the old `frame_*` files only (old
  clip rows go as today; their files are overwritten when the new clips are made). A clip over
  10 s still gets its described end frame drawn (it may start the next scene); this only
  happens to plans made before the switch. A continuing scene's own `start_frame` text is
  ignored. The planner clamp also clears `continues` when the previous scene has no end-frame
  description, so a continuing scene always has a start to pick up. A clip's cost reason
  counts every picture sent, frames included ("4 reference pictures").
- Two existing tests describe the old default and now pass `keyframes=False`:
  `test_api` (old database gains recipe columns) and `test_assets` (prompt unchanged without
  usable assets).
- K2's walk-through ran on the K1 code in the working tree (tests green, before K1's review
  fixes) instead of waiting for the K1 commit, so both reviews ran at the same time.

### K1 — backend
- A video already marked practice keeps making practice media (thumbnail, frames, clips) even
  after practice mode is turned off, so Retry never pays for clips animated from stand-in
  pictures. A real video is a new video. (Review finding.)
- `plan_video` works from one snapshot of the recipe, so the brief and the clamps agree even
  if the recipe is edited while the planner runs.
- The image price is looked up only when there are pictures to draw, so a clip-only retry
  never needs one.
- The frame guidance is part of the brief, not the planner's fixed instructions: one agent
  serves both, and the prompt with the switch off is unchanged.
- `costs.py` needed no edit: `Stage.frames` lives in `models.py`, and recording and the
  summary work for any stage.
- The estimate prices frames from a transient `Pipeline` (never saved), so it reuses the
  planner's clip count as is.
- Declined review finding: grouping the frames to draw per scene (the grouped version came
  out longer).
- `pipeline.py` is 731 lines (568 before): the frame helpers sit beside the reference
  helpers, outside `_generate`. Next clean-up if it grows: move scene assets, references and
  frames into one `pictures.py`.

### K2 — frontend
- The switch caps only what the clip-length control shows and its top. The stored clip length
  changes only when the owner moves that control, so every existing recipe (15 s, switch on)
  keeps its 15 s for when the switch goes off. Estimates price the stored value; the server
  caps it. (Review finding: saving a rename silently stored 10 s.)
- A recipe without a `keyframes` value reads as on, like the server's default.
- Under the switch, a short visible line (pictures per clip, about 7 cents outside practice
  mode); the spec's full help line is under "What is this?", like the form's other fields.
- `fetchEstimate` takes one object of recipe fields. The estimate clears while new inputs are
  priced, so an old price never sits beside the new settings.
- A scene shows its start and end pictures as soon as they exist, before its clip; a picture
  that fails to load shows its alt text. The frontend plan type leaves out the frame
  descriptions: the page reads the clip's frame keys only.
- The video page's practice notice says the start and end pictures are coloured stand-ins too.

## Done (2026-11-24)
- Works in tests and practice mode: "Smooth scenes" on every recipe (on by default, existing
  recipes too; clips at most 10 s). The planner describes each scene's first and last picture
  and which scenes continue; generation draws missing frames after the thumbnail (stage
  `frames`, in the budget check), then animates each clip from start to end frame with up to
  two character faces; retries and reviewer remakes reuse frames, re-planning deletes them.
- Web app: the switch, the 10 s cap on the clip length, estimates with the pictures, start →
  end pictures beside each scene, "Start and end frames" on the costs page, one help article.
- Gates: backend 112 passed; `pnpm check` 0 errors, `pnpm build` ok, vitest 31 passed. The
  practice walk-through in Chrome passed every step. No paid or network calls were made.
- UNCONFIRMED until the first real smooth video: Omni taking two frames plus character faces
  in one call (and whether frames count toward its 6 pictures), how closely it lands on the
  end frame, and the real input-token cost of frame pictures with references.
- Restart the app: new recipe column and API fields. `pnpm build` already swapped the page, so
  until then the switch shows but does nothing and scenes show no pictures.
- Next clean-up if it grows: `pipeline.py` is 731 lines (see the K1 decisions).
