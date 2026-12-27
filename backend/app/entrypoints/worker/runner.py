"""Run one stage in an isolated native process. Never publish a stale attempt."""

import os
import shutil
import signal
import sys
import threading
import traceback

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import DATA, Session
from app.core.registry import metadata as metadata
from app.modules.assets.public import Asset
from app.modules.clipping.public import Draft
from app.modules.editor.public import Revision
from app.modules.explore.public import Source
from app.modules.jobs.public import TERMINAL, Artifact, Job, job_workspace, submit, update
from app.modules.jobs.workflows import STEPS
from app.modules.projects.public import Project


def watch():
    os.read(0, 1)
    os.killpg(os.getpgrp(), signal.SIGTERM)


def remember_music(job_id, token):
    """Record metadata before any transfer so an interrupted job retries picture-only."""
    with Session.begin() as db:
        job = db.get(Job, job_id, with_for_update=True)
        if job.token != token or job.state in TERMINAL:
            raise SystemExit(0)
        job.params = job.params | {"videoOnly": True}
        project = db.get(Project, job.project)
        if project.source:
            source = db.get(Source, project.source, with_for_update=True)
            source.info = source.info | {"music": True}


def run(job_id, step, token):
    from app.modules.media.services import process

    adapted = False
    watch_ready = False
    local_ranker = None
    rank_language = None
    with Session() as db:
        job = db.get(Job, job_id)
        video_only = False
        if step == "fetch":
            project = db.get(Project, job.project)
            source = db.get(Source, project.source) if project.source else None
            video_only = (
                bool(job.params.get("videoOnly"))
                or bool(source and source.info.get("music"))
                or job.params.get("generate", {}).get("genre") == "Music"
            )
        asset = None if step == "fetch" else db.get(Asset, job.params["asset"])
        params = job.params
        if step == "rank":
            from app.modules.clipping.voices import read

            if "creatorStyle" not in params:
                params = params | {"creatorStyle": read(db, params.get("creator"))}
        if step == "revision":
            draft = db.get(Draft, params["draft"])
            revision = db.get(Revision, params["revision"])
            params = params | {"edit": revision.edit, "original": draft.info}
        if job.kind == "export":
            params = params | {"edit": db.get(Revision, params["revision"]).edit}
            if issue := db.get(Project, job.project).export_issue(asset, params["edit"]):
                raise ValueError(issue)
        needs = {
            "proxy": ["inspect"],
            "transcript": ["signals"],
            "rank": ["signals", "transcript"],
            "previews": ["transcript", "rank"],
            "validate": ["encode"],
        }
        previous = {}
        if step in needs:
            previous = {
                a.step: a.data
                for a in db.scalars(
                    select(Artifact).where(Artifact.job == job_id, Artifact.step.in_(needs[step]))
                )
            }
        if step in ("rank", "previews"):
            from app.modules.analytics.feedback import control_group, for_run
            from app.modules.clipping import ranker
            from app.modules.clipping.preferences import apply_examples, for_job

            models = {}
            language = ranker.spoken_language(
                previous["transcript"], params.get("language", "auto")
            )
            if params.get("personalize") and params.get("rankBefore"):
                if not ranker.in_scope(db, job):
                    # A retry may use a new standard shortlist, never a revoked one.
                    if step == "previews" and not previous["rank"].get("standardOnly"):
                        raise ValueError(
                            "Clip preferences changed. Start a new generation with current settings."
                        )
                    params = params | dict(personalize=False, fresh=False, feedbackScope=None)
                else:
                    rank_language = language
                    models = ranker.for_job(db, job, rank_language)
            params = params | for_job(db, params)
            # Holdout jobs still use the same review model.
            examples = {}
            if params.get("feedbackScope") and not control_group(asset.digest):
                examples = for_run(db, job, language)
            if step == "rank":
                trained = {genre for genre, model in models.items() if model.weights}
                params = params | {"extraGenres": sorted(trained.union(examples))}
            elif rank_language is not None or params.get("feedbackScope"):
                moments = previous["rank"]["moments"]
                limit = params["limit"]
                watch_ready = bool(moments and moments[0]["genre"] in examples)
                if rank_language is not None and not params.get("prompt"):
                    local_ranker = ranker.apply(moments, models, limit)
                if watch_ready:
                    adapted = apply_examples(
                        moments, examples, limit, models=models, votes=params["preferences"]
                    )
                # Both signals share a single reserve candidate.
                del moments[limit + int(params["quality"] == "studio") :]
    folder = DATA / "jobs" / job_id / token
    folder.mkdir(parents=True, exist_ok=True)

    last_progress = -1

    def progress(ratio):
        nonlocal last_progress
        steps = STEPS[job.kind]
        percent = int(100 * (steps.index(step) + min(0.99, ratio)) / len(steps))
        if last_progress >= percent:
            return
        last_progress = percent
        with Session.begin() as db:
            current = db.get(Job, job_id, with_for_update=True)
            if current.token != token or current.state in TERMINAL:
                raise SystemExit(0)
            current.progress = percent

    if step == "fetch":
        from app.modules.media.links import fetch, store

        restore = job.params.get("restoreAsset")
        result = fetch(
            job.params["url"],
            folder,
            progress,
            video_only=video_only,
            on_music=lambda: remember_music(job_id, token),
            **({"recovery": True} if restore else {}),
        )
        if restore:
            from app.modules.media.public import source as original_file
            from app.modules.media.sound import verify_recovery

            with Session() as db:
                original = original_file(db.get(Asset, restore))
            verify_recovery(original, folder / result["file"])
    else:
        result = process(step, asset, params, previous, folder, progress)
    with Session.begin() as db:
        job = db.get(Job, job_id, with_for_update=True)
        if job.token != token or job.state in TERMINAL:
            return
        if step == "rank" and job.params.get("rankBefore") and not params.get("personalize"):
            result["standardOnly"] = True
        if rank_language is not None:
            if not ranker.in_scope(db, job, lock=True):
                shutil.rmtree(folder, ignore_errors=True)
                raise ValueError(
                    "Clip preferences changed. Start a new generation with current settings."
                )
            if (
                local_ranker
                and local_ranker["ready"]
                and ranker.for_job(db, job, rank_language, lock=True) != models
            ):
                shutil.rmtree(folder, ignore_errors=True)
                raise RuntimeError(
                    "Clip preferences changed during rendering. Retry with current reviews."
                )
        if watch_ready:
            # Rendering runs without database locks. Never commit a revoked decision.
            from app.modules.analytics.public import Grant
            from app.modules.niches.public import Niche

            db.get(Niche, job.niche_id, with_for_update={"read": True})
            db.scalar(
                select(Grant)
                .filter_by(account=params["feedbackScope"]["account"])
                .with_for_update(read=True)
            )
            if for_run(db, job, language) != examples:
                shutil.rmtree(folder, ignore_errors=True)
                raise RuntimeError("Feedback changed during rendering. Retry with current access.")
        if step == "fetch":
            project = db.get(Project, job.project, with_for_update=True)
            if project.asset or project.deleted_at:
                raise ValueError("This project already has footage or is in Trash.")
            store(folder, result)
            asset = db.scalar(
                insert(Asset).values(**result).on_conflict_do_nothing().returning(Asset)
            )
            if not asset:
                asset = db.scalar(select(Asset).filter_by(digest=result["digest"]))
            asset.downloaded = True
            project.asset = asset.id
            if job.params.get("restoreAsset"):
                project.title = (
                    project.title.removesuffix(" · Sound recovery") + " · Audio restored"
                )
            elif not project.source:
                project.title = os.path.splitext(result["name"])[0] or project.title
            generate = job.params["generate"]
            if video_only or job.params.get("videoOnly"):
                generate = generate | {
                    # A gameplay video may credit background music. Keep its selected genre.
                    "genre": generate.get("genre", "Auto"),
                    "language": "off",
                    "captions": False,
                    "captionLanguage": "source",
                    "speaker": False,
                    "tighten": False,
                    "master": False,
                    "storyMode": False,
                    "editorial": False,
                    "corrected": [],
                }
            from app.modules.media.sound import youtube_url

            result = {
                "asset": asset.id,
                "sourceVideo": youtube_url(job.params["url"]),
                "videoOnly": bool(video_only or job.params.get("videoOnly")),
            }
            job.params = {"asset": asset.id, "generate": generate}
        if job.kind == "export":
            project = db.get(Project, job.project, with_for_update=True)
            if issue := project.export_issue(db.get(Asset, asset.id), params["edit"]):
                raise ValueError(issue)
        if step == "revision":
            draft = db.get(Draft, params["draft"], with_for_update=True)
            if draft and draft.info.get("previewJob") == job_id:
                # A slow render must never replace a newer save.
                info = draft.info.copy()
                for key in ("previewJob", "inspection", "story", "thumbnail", "poster"):
                    info.pop(key, None)
                draft.info = info | result
                from app.modules.analytics.public import capture

                capture(db, draft, "edit")
        db.add(Artifact(job=job_id, step=step, data=result))
        if step == "signals" and result.get("loopSeconds"):
            row = db.get(Asset, asset.id, with_for_update=True)
            row.info = row.info | {"loopSeconds": result["loopSeconds"]}
        if step == "proxy":
            db.get(Asset, asset.id).info = result
            if job.params.get("generate"):
                submit(
                    db,
                    job.project,
                    "clip",
                    job.params["generate"] | {"asset": asset.id},
                    "first-" + asset.id,
                )
        if step == "previews":
            for info in result["drafts"]:
                from app.core.db import uid
                from app.modules.analytics.public import capture

                draft = Draft(id=uid(), project=job.project, job=job_id, info=info)
                db.add(draft)
                db.flush()
                capture(db, draft, "suggested")
        if step == STEPS[job.kind][-1]:
            job.result = result if step == "validate" else {"count": len(result.get("drafts", []))}
            if step == "previews":
                job.result = job.result | {
                    "loopSeconds": result.get("loopSeconds"),
                    "spoken": result.get("spoken"),
                    "skipped": result.get("skipped", 0),
                    "localRanker": local_ranker,
                    "watchRanking": {"ready": watch_ready, "changed": adapted},
                    "rankLanguage": language,
                }
            update(db, job, "done", "Complete", 100)
        else:
            # A finished activity may wait for a worker slot before the next stage starts.
            steps = STEPS[job.kind]
            job.state = "queued"
            job.stage = "Waiting for next step"
            job.progress = int(100 * (steps.index(step) + 1) / len(steps))


if __name__ == "__main__":
    threading.Thread(target=watch, daemon=True).start()
    job_id, step, token = sys.argv[1:]
    with job_workspace(job_id, Session):
        try:
            run(job_id, step, token)
        except Exception as e:
            traceback.print_exc()
            with Session.begin() as db:
                current = db.get(Job, job_id, with_for_update=True)
                if current.token == token and current.state not in TERMINAL:
                    current.error = str(e)[-450:]
            sys.exit(2 if isinstance(e, ValueError) else 1)
