# Feature: open up stopped videos · sort the video list

Owner's request (2026-11-23): "more openness on stopped videos, each clip should be shown and
then an option to still go through" — clarified: *"an option to stitch the clips as they are
and then publish"*. Plus simple sorts and filters on the Videos page: sort by name / time,
filter by recipe and by "category", which the owner defines as the video's status
(rejected, stopped, finished…).

## 1. Every made clip is watchable (video page)
- On the video page, each scene in the plan shows a small inline player for its clip when the
  clip is made (`clip.storage_key` set): `src="/api/media/{storage_key}"`, `preload="metadata"`,
  9:16, small. Scenes not made yet keep the existing "clip still to make" text.
- Shown for every status (cheap, no condition), hidden when `media_deleted_at` is set.
- Lives in `VideoPlan.svelte` (it already lists scenes with clip state). No new endpoint:
  clips already come back from `GET /videos/{id}`.

## 2. "Publish as it is" for a stopped video
- New route `POST /videos/{id}/publish-as-is`. Allowed only when `status == failed` and
  `failed_status` is `generating` or `reviewing`, and at least one clip is made.
  Otherwise 409 with a plain-language message (e.g. "No clips have been made yet, so there is
  nothing to publish." / "Only a stopped video with finished clips can be published as it is.").
- It stitches **only the made clips, in index order** into `final.mp4` (reuse `stitch.stitch`
  and the recipe's `video_resolution`, same as `_generate`), then sets `status = approved`,
  clears `error` and `failed_status`. The scheduler then publishes it exactly like a normal
  approval (practice rules, Y2 double-upload guard, missing thumbnail is fine — publish
  already skips it).
- No paid call, no budget check, no quality check, no lesson written. Pressing the button is the
  human approval.
- Put the logic in `app/pipeline.py` as one small public function (it owns the clip/final keys);
  the route only maps its error to a 409. An ffmpeg failure leaves the video `failed` as it was
  and returns a plain message.
- Frontend: in the "Why it stopped" card, next to Retry, a second button
  **"Publish as it is"** (practice wording when practice applies, like Approve does), shown only
  when the rule above allows it (failed_status generating/reviewing and ≥1 made clip). One
  line of help text: "Joins the N clips already made, skips the missing ones and the quality
  check, and publishes." Use `confirm()` before calling — it publishes for real.
- Add one short help article in `backend/app/help_articles.json` (keywords: stopped,
  publish anyway, as it is, clips).

## 3. Videos page: sort
- Recipe filter and status ("Show one step") filter already exist — keep them; rename the
  status filter label to "Show one status" if that reads better to a non-technical user.
- Add a "Sort by" select: Newest first (default), Oldest first, Name A–Z, Name Z–A.
  Client-side sort of the loaded list; untitled videos sort as "A new video". Put the sort in a
  tiny pure function in `frontend/src/lib/` with one vitest.

## Tests (few, behavioural)
Backend (stitch faked or real ffmpeg, as the existing tests do; no paid calls):
- failed at `generating` with 2 of 3 clips made → publish-as-is → 200, `status == approved`,
  stitch got exactly the 2 made clip paths in order, no new cost event.
- failed at `reviewing` → allowed, becomes `approved`.
- failed at `queued` / failed at `approved` / not failed / zero made clips → 409, video unchanged.
Frontend: the sort function (name both ways, time both ways, untitled handling).

## Out of scope
Per-clip delete or remake, server-side sorting, new status categories.

## Manager decisions (2026-11-23)
- The route returns the updated video, like approve and retry do. Every refusal is a 409 with
  one plain sentence. An ffmpeg failure is a 409 too, with its plain message, and the video stays
  exactly as it was (still `failed`, same `failed_status` and `error`).
- Also refused: the video's files were cleaned up (`media_deleted_at` set) — "The clip files
  were cleaned up to save space, so there is nothing to publish." The button is hidden then too.
- Sort: `frontend/src/lib/sort.ts` exports `sortVideos(videos, order)`, which returns a new
  array; `order` is `'newest' | 'oldest' | 'name-az' | 'name-za'`. Time means `created_at`
  (ties by `id`); names compare case-insensitively ("apple" before "Banana").
- Status filter: "Show one status" / "All statuses".
- Test files: `backend/tests/test_publish_as_is.py`, `frontend/src/lib/sort.test.ts`. The
  409 test also covers the cleaned-up case and an ffmpeg failure.

## Fix 1 (2026-11-23): clips flagged for a remake are invisible
Owner: "i'm not seeing the clips". Real case: a video's 3 clips were made and paid for, the
quality check flagged all 3, which clears `clip.storage_key` (the remake signal), then the
remake stopped on the budget. The original files `videos/{id}/clip_{i}.mp4` are still on disk,
but the page shows "clip still to make" and publish-as-is refuses ("No clips have been made").

Fix — "as they are" means whatever clip file is on disk:
- `GET /videos/{id}`: each clip also returns `file`: the clip's media key when
  `videos/{id}/clip_{index}.mp4` exists in storage, else `null`. (Do not change `storage_key`
  semantics; the remake signal stays as it is.)
- `pipeline.publish_as_is`: use clips whose file exists on disk (same key), in index order,
  instead of `storage_key` set. The "no clips" refusal is based on that too.
- Frontend: the clip player and "Publish as it is" (button + "N clips" count) use `clip.file`.
  Scene label: `storage_key` → "clip made"; no `storage_key` but `file` → "flagged for a
  remake — the earlier version is shown"; neither → "clip still to make".
- Tests: a clip with a file on disk but `storage_key = None` is returned with `file` set, and
  publish-as-is stitches it. Update existing tests only where they assumed `storage_key`.

### Manager decisions (Fix 1)
- One small function, `pipeline.clip_file_key(storage, clip)`, says which clip file is on disk;
  `GET /videos/{id}` and publish-as-is both use it.
- The clip player's address carries `?v=<review round>`: a remake overwrites the same file, so
  without it the page could keep playing the earlier version. Holds while a video has at most
  one remake round.
- The Retry hint adds "Clips flagged for a remake are made again", since the page now shows
  them and Retry pays for them again. The help article says a flagged clip is joined as the
  version already made.
- Tests: `stopped_video` in `test_publish_as_is.py` gained `flagged=`; no existing test changed.
  Declined review finding: folding the flagged publish cases into the existing success test.
- The running app needs a restart to pick this up: the rebuilt page is served at once, but the
  old server sends no `file`, so clip players stay hidden until the restart.
