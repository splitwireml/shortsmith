"""Publish a stopped video as it is (docs/04-stopped-videos-and-sorting.md §2).

`POST /api/videos/{id}/publish-as-is` joins only the clips already made, in index order,
and approves the video. No paid call, no budget or quality check. Anything else is a 409
with one plain sentence and the video exactly as it was.

ffmpeg is faked here (like tests/test_engine.py does); the media calls are made to explode
so a test fails if the route tries to make a missing clip.
"""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlmodel import select

from app import media, stitch
from app.models import Clip, CostEvent, Video
from app.storage import Storage
from test_engine import make_pipeline

STOPPED = "The video service did not answer in time."


@pytest.fixture
def fake_stitch(monkeypatch):
    """Records each join; `fail` makes the next join raise the way stitch.run_ffmpeg does."""
    spy = SimpleNamespace(calls=[], fail=None)

    def join(paths, out, resolution="1080p"):
        if spy.fail:
            raise RuntimeError(spy.fail)
        spy.calls.append(([Path(p) for p in paths], Path(out), resolution))
        Path(out).write_bytes(b"final")

    async def no_paid_media(*args, **kwargs):
        raise AssertionError("publish-as-is must not make any media")

    monkeypatch.setattr(stitch, "stitch", join)
    monkeypatch.setattr(media, "generate_clip", no_paid_media)
    monkeypatch.setattr(media, "generate_thumbnail", no_paid_media)
    return spy


def stopped_video(session, config, *, made=(0, 2), flagged=(), status="failed",
                  failed_status="generating", media_deleted=False) -> Video:
    """A 3-scene video at 720p. Clips `made` (by index) are on disk with a storage_key;
    clips `flagged` for a remake are on disk with storage_key cleared; the rest still to make."""
    p = make_pipeline(session, video_resolution="720p")
    v = Video(pipeline_id=p.id, status=status, title="Why cats land on their feet",
              failed_status=failed_status if status == "failed" else None,
              error=STOPPED if status == "failed" else None,
              media_deleted_at=datetime.now(UTC) if media_deleted else None)
    session.add(v)
    session.commit()
    session.refresh(v)
    storage = Storage(config.media_dir)
    for index in (2, 0, 1):  # rows out of index order: the join must still follow index
        key = f"videos/{v.id}/clip_{index}.mp4"
        if (index in made or index in flagged) and not media_deleted:
            storage.put(key, f"clip {index}".encode())
        session.add(Clip(video_id=v.id, index=index, prompt=f"scene {index}", seconds=3,
                         storage_key=key if index in made else None))
    session.commit()
    return v


def cost_events(session) -> int:
    session.expire_all()
    return len(session.exec(select(CostEvent)).all())


@pytest.mark.parametrize("where", ["generating", "reviewing"])
def test_joins_only_the_made_clips_in_order_and_approves(client, session, config, fake_stitch,
                                                         where):
    video = stopped_video(session, config, failed_status=where)
    events_before = cost_events(session)

    done = client.post(f"/api/videos/{video.id}/publish-as-is")

    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["error"], done.json()["failed_status"]) == (
        "approved", None, None)
    page = client.get(f"/api/videos/{video.id}").json()
    assert (page["status"], page["error"], page["failed_status"]) == ("approved", None, None)

    storage = Storage(config.media_dir)
    [(paths, out, resolution)] = fake_stitch.calls
    assert paths == [storage.path(f"videos/{video.id}/clip_0.mp4"),
                     storage.path(f"videos/{video.id}/clip_2.mp4")]
    assert out == storage.path(f"videos/{video.id}/final.mp4")
    assert resolution == "720p"  # the recipe's video size
    assert storage.exists(f"videos/{video.id}/final.mp4")
    assert cost_events(session) == events_before  # no paid call, nothing in the ledger
    # The missing clip stays missing; nothing was made for it.
    assert [c["storage_key"] is None for c in page["clips"]] == [False, True, False]


REFUSED = {
    "failed while planning": dict(failed_status="queued"),
    "failed while publishing": dict(failed_status="approved"),
    "not stopped": dict(status="awaiting_approval"),
    "no clips made yet": dict(made=()),
    "files cleaned up": dict(media_deleted=True),
}


@pytest.mark.parametrize("case", REFUSED)
def test_refused_leaves_the_video_exactly_as_it_was(client, session, config, fake_stitch, case):
    video = stopped_video(session, config, **REFUSED[case])
    before = client.get(f"/api/videos/{video.id}").json()

    refused = client.post(f"/api/videos/{video.id}/publish-as-is")

    assert refused.status_code == 409, refused.text
    assert isinstance(refused.json()["detail"], str) and refused.json()["detail"]
    assert client.get(f"/api/videos/{video.id}").json() == before
    assert fake_stitch.calls == []


def test_ffmpeg_failure_is_a_409_and_the_video_stays_stopped(client, session, config,
                                                             fake_stitch):
    video = stopped_video(session, config)
    before = client.get(f"/api/videos/{video.id}").json()
    fake_stitch.fail = "Joining the clips together failed. Invalid data found."

    refused = client.post(f"/api/videos/{video.id}/publish-as-is")

    assert refused.status_code == 409, refused.text
    assert "Joining the clips together failed" in refused.json()["detail"]
    after = client.get(f"/api/videos/{video.id}").json()
    assert after == before  # still failed, same failed_status and error
    assert (after["status"], after["failed_status"], after["error"]) == (
        "failed", "generating", STOPPED)


# Fix 1: a clip the quality check flagged for a remake has storage_key cleared (the remake
# signal), but its earlier file is still on disk. "As they are" means whatever file is on disk.


def test_page_returns_each_clip_file_on_disk_even_when_flagged_for_a_remake(client, session,
                                                                             config):
    video = stopped_video(session, config, made=(0,), flagged=(1,))

    clips = client.get(f"/api/videos/{video.id}").json()["clips"]

    key = [f"videos/{video.id}/clip_{i}.mp4" for i in range(3)]
    assert [c["file"] for c in clips] == [key[0], key[1], None]
    assert [c["storage_key"] for c in clips] == [key[0], None, None]  # remake signal untouched
    assert client.get(f"/api/media/{clips[1]['file']}").status_code == 200  # playable


@pytest.mark.parametrize("made, flagged, joined", [
    ((), (0, 1, 2), (0, 1, 2)),  # the owner's case: all 3 flagged, then the remake stopped
    ((2,), (0,), (0, 2)),        # flagged and made mix; the missing clip 1 is skipped
], ids=["all flagged", "flagged made and missing"])
def test_publish_as_is_joins_clips_flagged_for_a_remake(client, session, config, fake_stitch,
                                                       made, flagged, joined):
    video = stopped_video(session, config, made=made, flagged=flagged)

    done = client.post(f"/api/videos/{video.id}/publish-as-is")

    assert done.status_code == 200, done.text
    assert done.json()["status"] == "approved"
    storage = Storage(config.media_dir)
    [(paths, _, _)] = fake_stitch.calls
    assert paths == [storage.path(f"videos/{video.id}/clip_{i}.mp4") for i in joined]
