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
