"""Dev server for UI walkthroughs: the real app, entirely in practice mode.

    cd backend && uv run python tests/practice_server.py

Runs on 127.0.0.1:8484 (or $PRACTICE_PORT, when the owner's app holds
8484) with a throwaway temp data folder, a fake Gemini
key, practice mode on, and every text agent (planner, reviewer, analyst,
helper) replaced by the scripted fakes in this folder — so a whole UI
walkthrough, help “ask” and recipe suggestion included, never makes a
real call. The model lists behind Settings → AI models are answered from
the canned catalogues in tests/catalog (catalog_fake.py), with your own
server's list failing. It never touches the owner's `.env`,
`credentials.json` or `data/`.
Temporary files, including saved test keys, are left in the temp folder it prints, for
inspection after it stops.
The update checker talks only to a throwaway local git remote in that folder.
"""

# What “Describe it in a sentence” fills in on the practice server.
SUGGESTION = {
    "name": "Practice cats",
    "niche": "Cute and surprising things cats do",
    "objective": "Delight viewers with one charming cat moment per video",
    "audience": "Cat lovers of all ages",
    "region_notes": "Plain international English",
    "genre": "Feel-good animal stories",
    "art_style": "Soft, friendly cartoon cats in bright colours",
    "target_seconds": 25,
    "every_days": 1,
    "videos_per_run": 1,
    "approval_mode": "manual",
    "auto_approve_score": 8,
    "visibility": "private",
    "extra_notes": "One cat hero, a tiny problem, and a happy ending.",
}

PRACTICE_ANSWER = (
    "This is a scripted practice answer, so no AI was called. In the real "
    "app the assistant answers from the help articles — try the search "
    "above for the article that covers your question."
)

PRACTICE_ANALYSIS = {
    "lessons_to_add": ["Practice runs: open with the surprising moment in the first two seconds."],
    "lesson_ids_to_retire": [],
}

import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

# Run as a plain script, sys.path starts in tests/; the app lives beside it.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _practice_repo(folder: Path) -> Path:
    # The update check also inherits these settings, not the owner's Git config.
    for name in list(os.environ):
        if name.startswith("GIT_"):
            del os.environ[name]
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")

    def git(cwd: Path, *args: str) -> None:
        subprocess.run(["git", *args], cwd=cwd, check=True, stdin=subprocess.DEVNULL)

    def commit(cwd: Path, text: str) -> None:
        (cwd / "version.txt").write_text(text + "\n", encoding="utf-8")
        git(cwd, "add", "version.txt")
        git(cwd, "-c", "user.name=Shortsmith Practice", "-c", "user.email=practice@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", text)
        git(cwd, "push", "-q", "origin", "main")

    git(folder, "init", "-q", "--bare", "-b", "main", "origin.git")
    git(folder, "clone", "-q", "origin.git", "copy")
    repo = folder / "copy"
    commit(repo, "Practice version")
    git(folder, "clone", "-q", "origin.git", "author")
    commit(folder / "author", "Practice change: nicer captions")
    return repo


def _stub_youtube() -> None:
    """Replace every YouTube entry point with in-memory answers.

    Clicking “Connect YouTube” in a walkthrough must never open a
    real Google sign-in. The upload stub ignores the practice flag, so
    even switching practice mode off in Settings cannot reach
    YouTube from here; media generation is the app's own practice
    path, which the seeded Settings below turn on.
    """
    import uuid

    from app import youtube

    state = {"connected": False}

    def connect(_config) -> None:
        state["connected"] = True

    def disconnect(_config) -> None:
        state["connected"] = False

    def status(_config) -> dict:
        return {
            "connected": state["connected"],
            "channel_title": "Practice Channel" if state["connected"] else None,
            "needs_reconnect": False,
        }

    youtube.connect = connect
    youtube.disconnect = disconnect
    youtube.status = status
    youtube.upload = lambda _config, **_kw: f"practice-{uuid.uuid4().hex[:8]}"
    youtube.set_thumbnail = lambda _config, _youtube_id, _path: None
    youtube.fetch_stats = lambda _config, _youtube_id, *, with_analytics: {
        "views": 0, "likes": 0, "comments": 0,
    }


def create_practice_app():
    """The app on a temp folder with a fake key. Importing this runs nothing."""
    from sqlmodel import Session

    from app import media, voice
    from app.config import Config
    from app.db import get_settings
    from app.main import create_app
    from catalog_fake import answer_lists_offline, practice_catalogues

    _stub_youtube()
    # Model lists come from the canned catalogues the tests use, never the
    # network; your own server's list fails here (docs/15, decision 31).
    answer_lists_offline(practice_catalogues)

    data_dir = Path(tempfile.mkdtemp(prefix="shortsmith-practice-"))
    repo_dir = _practice_repo(data_dir)
    config = Config(
        _env_file=None,  # never the owner's .env
        env_path=data_dir / ".env",
        credentials_path=data_dir / "credentials.json",
        gemini_api_key="practice-fake-key-not-real",
        google_client_id="",
        google_client_secret="",
        openrouter_api_key="",
        sunra_api_key="",
        openai_api_key="",
        openai_base_url=Config.model_fields["openai_base_url"].default,
        data_dir=data_dir,
        repo_dir=repo_dir,
        update_failed="",
    )
    app = create_app(config)
    with Session(app.state.engine) as session:
        settings = get_settings(session)
        settings.practice_mode = True
        session.add(settings)
        session.commit()
    # The fake key cannot pass a real lookup; the system check says it works.
    media.check_key = lambda config: True
    # Media and voices stay on the practice path even if practice mode
    # is switched off in Settings during the walkthrough.
    real_clip, real_image = media.generate_clip, media.generate_image
    real_create_voice, real_speak = voice.create_voice, voice.speak

    async def practice_clip(prompt, seconds, *, settings, **kw):
        return await real_clip(
            prompt, seconds, settings=settings.model_copy(update={"practice_mode": True}), **kw
        )

    async def practice_image(prompt, *, settings, **kw):
        return await real_image(
            prompt, settings=settings.model_copy(update={"practice_mode": True}), **kw
        )

    async def practice_create_voice(*args, settings, **kw):
        return await real_create_voice(
            *args, settings=settings.model_copy(update={"practice_mode": True}), **kw
        )

    async def practice_speak(*args, settings, **kw):
        return await real_speak(
            *args, settings=settings.model_copy(update={"practice_mode": True}), **kw
        )

    async def practice_delete_voice(*args, **kw):
        return None  # practice voices live nowhere; never call Google

    media.generate_clip = practice_clip
    media.generate_image = practice_image
    voice.create_voice = practice_create_voice
    voice.speak = practice_speak
    voice.delete_voice = practice_delete_voice
    print(f"Practice data folder: {data_dir}\nPractice repo_dir: {repo_dir}", flush=True)
    return app


def main() -> None:
    import uvicorn

    from app.agents import helper
    from fakes import PLAN, fake_analyst, fake_helper, fake_model, fake_text_agents

    # Fresh temp DB: first two made are 1 and 2; the clamp drops ids not offered, so safe with none.
    # Start and end frames throughout, the last scene continuing the second,
    # so a walkthrough shows the smooth-scenes pictures on the video page.
    # A cast and lines in scenes 0 and 1 too: each recipe's "who speaks" clamp
    # keeps or drops them (a characters recipe renames Mira to made character 1).
    practice_plan = {
        **PLAN,
        "cast": [
            {"name": "Mira", "voice": "a bright, quick girl's voice",
             "look": "a girl of about ten in a red raincoat", "asset_id": 1},
            {"name": "Professor Paws", "voice": "a slow, deep, kindly voice",
             "look": "a grey cat in round glasses and a bow tie", "asset_id": None},
        ],
        "scenes": [
            {**PLAN["scenes"][0], "asset_ids": [1, 2], "speaker_id": 1,
             "start_frame": "An orange cartoon cat upside down above a sofa, wide shot, bright light.",
             "end_frame": "The cat mid-air, beginning to twist its front half, teal background.",
             "continues": False,
             "lines": [{"speaker": "Mira", "how": "with a gasp", "text": "It's falling!"},
                       {"speaker": "Professor Paws", "how": "calmly", "text": "Watch closely."}]},
            {**PLAN["scenes"][1], "asset_ids": [1],
             "start_frame": "The cat mid-air with its front half twisted, medium shot.",
             "end_frame": "The cat twisted upright, all four paws reaching down to land.",
             "continues": False,
             "lines": [{"speaker": "Professor Paws", "how": "", "text": "Front half first, then the back."}]},
            {**PLAN["scenes"][2],
             "start_frame": "",
             "end_frame": "The cat landed softly on all four paws, looking pleased, close shot.",
             "continues": True},
        ],
    }

    with ExitStack() as stack:
        stack.enter_context(fake_text_agents(practice_plan))
        stack.enter_context(fake_analyst(PRACTICE_ANALYSIS))
        stack.enter_context(fake_helper(PRACTICE_ANSWER))
        stack.enter_context(helper.suggest_agent.override(model=fake_model(SUGGESTION)))
        app = create_practice_app()
        # The owner's app holds 8484; a walkthrough alongside it picks
        # another port, e.g. PRACTICE_PORT=8485.
        port = int(os.environ.get("PRACTICE_PORT", "8484"))
        print(f"Practice server: http://127.0.0.1:{port} (Ctrl-C to stop)")
        uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
