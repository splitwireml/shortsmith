"""A3: a character's voice reaches the video as a voice-over (docs/05-assets.md, "Voice-over").

No network, no money: practice mode with real ffmpeg, or the paid functions replaced.
Interface choices where the spec is silent:
- `pipeline` calls `voice.speak` and `stitch.mix_voice` through their modules, so a test can
  replace them. `speak` is async like media's functions; its string arguments are the line
  and the voice id. `mix_voice(clip_path, wav_path, out_path)` takes paths (str or Path).
- "A1 behaviour" for a speaker without a usable voice: no speech, no mix; a ready character
  keeps `Narration, spoken by …: "<line>"` for Omni, anyone else the plain `Narration:` line.
"""

import asyncio
import base64
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest import approx

from app import media, pipeline, stitch
from app.db import get_settings
from app.models import Settings, UnitKind
from app.storage import Storage
from fakes import GOOD_REVIEW, PLAN, fake_text_agents, flag_clip
from test_assets import add_asset, paid_media, plan_with, set_practice, two_second_wav
from test_engine import advance_until_rest, events_for, make_pipeline, queue_video

LONG_LINE = "Every fox in this library has read every single book twice."  # 11 words ≈ 4.4 s > a 3 s clip
SHORT_LINE = "Then they nap."  # 3 words ≈ 1.2 s
NO_TALK = "No narration and no dialogue: natural sound and music only."
VOICE = "a warm, bright young voice"


def with_lines(plan: dict, *lines: str) -> dict:
    """The plan with its first scenes' narration replaced by `lines`."""
    for scene, line in zip(plan["scenes"], lines):
        scene["narration"] = line
    return plan


def spy_speech(monkeypatch, answer=None) -> list[tuple[str, str]]:
    """Records `(narration, voice_id)` per `voice.speak` call; `answer` stands in for it."""
    from app import voice

    said: list[tuple[str, str]] = []
    real = voice.speak

    async def speak(narration, voice_id, **kwargs):
        said.append((narration, voice_id))
        return await (answer or real)(narration, voice_id, **kwargs)

    monkeypatch.setattr(voice, "speak", speak)
    return said


def stream_seconds(path, stream: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", f"{stream}:0", "-show_entries",
         "stream=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def video_md5(path) -> str:
    """A hash of the video packets alone: equal before and after only if the stream was copied."""
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "md5", "-"],
        capture_output=True, text=True, check=True).stdout.strip()


def loudest_db(path) -> float:
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", "volumedetect",
         "-f", "null", "-"],
        capture_output=True, text=True, check=True).stderr
    return float(re.search(r"max_volume: (-?[\d.]+) dB", out).group(1))


def voice_events(session, video):
    return sorted((e for e in events_for(session, video) if e.stage == "voice"), key=lambda e: e.id)


def test_a_voiced_narrator_is_mixed_over_the_clip_and_speaks_again_on_a_remake(
    session, config, monkeypatch, tmp_path
):
    recipe = make_pipeline(session)  # practice mode: practice voice, real ffmpeg
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox",
                     pictures=("appearance-practice",), voice_prompt=VOICE,
                     voice_id="practice-voice-1")
    said = spy_speech(monkeypatch)
    made: list[tuple[str, bytes]] = []  # (prompt, file) per clip call, in order
    real_clip = media.generate_clip

    async def clip(prompt, seconds, **kwargs):
        result = await real_clip(prompt, seconds, **kwargs)
        made.append((prompt, result.data))
        return result

    monkeypatch.setattr(media, "generate_clip", clip)
    video = queue_video(session, recipe)
    answer = with_lines(plan_with(([mira.id], mira.id), ([mira.id], mira.id), ([], None)),
                        LONG_LINE, SHORT_LINE)

    with fake_text_agents(plan=answer, reviews=(flag_clip(0), GOOD_REVIEW)):
        advance_until_rest(session, video, config)  # plan, make, review → remake clip 0, review

    assert video.status == "awaiting_approval", video.error
    # Each voiced line is spoken with her voice, and spoken again for the remade clip.
    voice_id = "practice-voice-1"
    assert said == [(LONG_LINE, voice_id), (SHORT_LINE, voice_id), (LONG_LINE, voice_id)]
    assert len(made) == 4  # clips 0, 1, 2, then clip 0 again
    for prompt, line in ((made[0][0], LONG_LINE), (made[1][0], SHORT_LINE), (made[3][0], LONG_LINE)):
        assert "Narration" not in prompt and line not in prompt, prompt
        assert prompt.rstrip().endswith(NO_TALK), prompt
    # A scene nobody narrates keeps today's line, Omni's own audio.
    assert f'Narration: "{PLAN["scenes"][2]["narration"]}"' in made[2][0]
    assert NO_TALK not in made[2][0]

    storage = Storage(config.media_dir)
    for index, returned in ((0, made[3][1]), (1, made[1][1])):
        stored = storage.path(f"videos/{video.id}/clip_{index}.mp4")
        original = tmp_path / f"returned_{index}.mp4"
        original.write_bytes(returned)
        assert video_md5(stored) == video_md5(original)  # video stream copied, not re-encoded
        # As long as the clip — the 4.4 s line is cut, the 1.2 s line padded.
        assert stream_seconds(stored, "a") == approx(3, abs=0.1)
        assert loudest_db(stored) > -40  # the voice is in it: practice clips carry silence
    assert storage.path(f"videos/{video.id}/clip_2.mp4").read_bytes() == made[2][1]

    spoken = voice_events(session, video)
    assert [e.units for e in spoken] == approx([4.4, 1.2, 4.4], abs=0.5)  # words ÷ 2.5
    model = get_settings(session).voice_model
    assert all((e.unit_kind, e.model, e.cost_usd) == ("audio_seconds", model, 0) for e in spoken)
    # Each clip's line is recorded right after it is spoken, before its video.
    stages = [e.stage for e in sorted(events_for(session, video), key=lambda e: e.id)]
    assert [s for s in stages if s in ("voice", "video")] == [
        "voice", "video", "voice", "video", "video", "voice", "video"]


def test_a_speech_failure_fails_the_video_before_its_clip_is_paid_for(session, config, monkeypatch):
    recipe = make_pipeline(session)
    set_practice(session, False)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=("appearance",),
                     voice_prompt=VOICE, voice_id="voice_mira")
    video = queue_video(session, recipe)
    with fake_text_agents(plan=with_lines(plan_with(([mira.id], mira.id), ([], None), ([], None)),
                                          LONG_LINE)):
        asyncio.run(pipeline.advance(session, video, config))  # plan
    seen = paid_media(monkeypatch)
    failures = [RuntimeError("The voice service did not answer. Press Retry to try again.")]

    async def answer(*args, **kwargs):
        if failures:
            raise failures.pop()
        return media.MediaResult(data=two_second_wav(), units=2.0, unit_kind=UnitKind.audio_seconds)

    said = spy_speech(monkeypatch, answer)
    asyncio.run(pipeline.advance(session, video, config))  # generate

    session.refresh(video)
    assert (video.status, video.failed_status) == ("failed", "generating")
    assert video.error
    assert seen.clips == []  # speech comes first, so no clip was paid for
    assert voice_events(session, video) == []

    # Retry: the line is spoken, mixed over the clip, and priced as audio seconds on the video.
    mixed: list[bytes] = []

    def mix(clip_path, wav_path, out_path):
        mixed.append(Path(wav_path).read_bytes())
        Path(out_path).write_bytes(b"MIXED " + Path(clip_path).read_bytes())

    monkeypatch.setattr(stitch, "mix_voice", mix)
    video.status = "generating"  # what Retry does
    session.add(video)
    session.commit()
    asyncio.run(pipeline.advance(session, video, config))

    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert said == [(LONG_LINE, "voice_mira"), (LONG_LINE, "voice_mira")]
    assert mixed == [two_second_wav()]
    assert Storage(config.media_dir).path(f"videos/{video.id}/clip_0.mp4").read_bytes() == b"MIXED fake-mp4"
    [spoken] = voice_events(session, video)
    model = get_settings(session).voice_model
    assert (spoken.units, spoken.unit_kind, spoken.model) == (2.0, "audio_seconds", model)
    assert spoken.cost_usd == approx(2 * 25 * 18 / 1e6)  # 25 audio tokens a second, $18 per 1M


def test_a_speaker_without_a_usable_voice_keeps_the_a1_narration(session, config, monkeypatch):
    recipe = make_pipeline(session)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=("appearance",),
                     voice_prompt=VOICE, voice_id="practice-voice-1")
    video = queue_video(session, recipe)
    with fake_text_agents(plan=with_lines(plan_with(([mira.id], mira.id), ([], None), ([], None)),
                                          LONG_LINE)):
        asyncio.run(pipeline.advance(session, video, config))  # planned in practice: her voice counts
    session.refresh(video)
    assert video.plan["scenes"][0]["speaker_id"] == mira.id
    set_practice(session, False)  # a practice voice is never sent to Google
    seen = paid_media(monkeypatch)

    async def refuse(*args, **kwargs):
        raise AssertionError("speak must not be called for a voice that is not usable")

    said = spy_speech(monkeypatch, refuse)
    asyncio.run(pipeline.advance(session, video, config))  # generate

    session.refresh(video)
    assert video.status == "reviewing", video.error
    assert said == []
    prompt = seen.clips[0][0]
    # A ready character without a usable voice: Omni speaks, steered by the description (A1).
    assert f'Narration, spoken by Mira ({VOICE}): "{LONG_LINE}"' in prompt, prompt
    assert NO_TALK not in prompt
    assert Storage(config.media_dir).path(f"videos/{video.id}/clip_0.mp4").read_bytes() == b"fake-mp4"
    assert voice_events(session, video) == []


def test_speak_asks_the_sdk_for_audio_in_that_voice_and_decodes_the_wav(config, monkeypatch):
    from app import voice

    wav = two_second_wav()
    seen, payload = {}, {"data": base64.b64encode(wav).decode()}

    class Interactions:
        async def create(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                output_audio=SimpleNamespace(data=payload["data"]),
                usage=SimpleNamespace(total_input_tokens=42),
            )

    async def aclose():
        pass

    class Client:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(interactions=Interactions(), aclose=aclose)

    monkeypatch.setattr(voice.genai, "Client", Client)
    settings = Settings(practice_mode=False)
    out = asyncio.run(voice.speak("Hello brave world.", "voice_mira",
                                  settings=settings, config=config))

    assert seen["model"] == settings.voice_model
    assert seen["input"] == [
        {"type": "user_input", "content": [{"type": "text", "text": "Hello brave world."}]}]
    assert seen["response_format"] == {"type": "audio"}
    assert seen["generation_config"] == {"speech_config": [{"voice": "voice_mira"}]}
    assert (out.data, out.units, out.unit_kind, out.input_tokens) == (
        wav, approx(2.0), UnitKind.audio_seconds, 42)

    payload["data"] = base64.b64encode(b"not a wav").decode()
    with pytest.raises(RuntimeError, match="usable speech"):
        asyncio.run(voice.speak("Hello again.", "voice_mira", settings=settings, config=config))


def test_failed_clip_and_failed_mix_still_record_what_was_paid_for(session, config, monkeypatch):
    recipe = make_pipeline(session)
    set_practice(session, False)
    mira = add_asset(session, config, recipe, "Mira", role="narrator fox", pictures=("appearance",),
                     voice_prompt=VOICE, voice_id="voice_mira")
    video = queue_video(session, recipe)
    with fake_text_agents(plan=with_lines(plan_with(([mira.id], mira.id), ([], None), ([], None)),
                                          LONG_LINE)):
        asyncio.run(pipeline.advance(session, video, config))  # plan
    paid_media(monkeypatch)  # thumbnail and stitch stubs; the clip is replaced below
    clip_calls = []

    async def flaky_clip(prompt, seconds, **kwargs):
        clip_calls.append(prompt)
        if len(clip_calls) == 1:
            raise RuntimeError("The video service did not answer. Press Retry to try again.")
        return media.MediaResult(data=b"fake-mp4", units=float(seconds),
                                 unit_kind=UnitKind.video_seconds)

    monkeypatch.setattr(media, "generate_clip", flaky_clip)

    async def answer(*args, **kwargs):
        return media.MediaResult(data=two_second_wav(), units=2.0,
                                 unit_kind=UnitKind.audio_seconds)

    said = spy_speech(monkeypatch, answer)
    storage = Storage(config.media_dir)
    clip_key = f"videos/{video.id}/clip_0.mp4"

    def video_events():
        return [e for e in events_for(session, video) if e.stage == "video"]

    def retry_and_generate():
        video.status = "generating"  # what Retry does
        session.add(video)
        session.commit()
        asyncio.run(pipeline.advance(session, video, config))
        session.refresh(video)

    # The clip is refused after the line was spoken: the speech charge stays.
    asyncio.run(pipeline.advance(session, video, config))
    session.refresh(video)
    assert (video.status, video.failed_status) == ("failed", "generating")
    assert len(voice_events(session, video)) == 1
    assert video_events() == [] and not storage.exists(clip_key)

    # The clip arrives but the mix fails: both charges stay, the clip does not.
    def broken_mix(clip_path, wav_path, out_path):
        raise RuntimeError("Mixing the voice-over failed. Press Retry to try again.")

    monkeypatch.setattr(stitch, "mix_voice", broken_mix)
    retry_and_generate()
    assert (video.status, video.failed_status) == ("failed", "generating")
    assert len(voice_events(session, video)) == 2
    [paid_clip] = video_events()
    assert paid_clip.units == 3 and paid_clip.cost_usd > 0
    assert "could not be mixed" in paid_clip.reason
    assert not storage.exists(clip_key)

    def mix(clip_path, wav_path, out_path):
        Path(out_path).write_bytes(b"MIXED " + Path(clip_path).read_bytes())

    monkeypatch.setattr(stitch, "mix_voice", mix)
    retry_and_generate()
    assert video.status == "reviewing", video.error
    assert said == [(LONG_LINE, "voice_mira")] * 3  # each attempt speaks and records again
    assert len(voice_events(session, video)) == 3
    assert storage.path(clip_key).read_bytes() == b"MIXED fake-mp4"
