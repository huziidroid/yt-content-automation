"""Use identical candidate inputs in every scope, including replay after reset."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from test_analytics_isolation import connect, seed
from test_analytics_isolation import studio as studio

from app.core import db
from app.modules.clipping.services import rank
from app.modules.niches.public import Niche
from app.modules.projects.api.v1.router import ClipOptions


def picks(**options):
    # A tie by design. Only the second candidate opens on an immediate threat.
    lines = [
        "A quiet morning at the river gave us enough shade to rest our legs.",
        "An enemy attack near the harbor forced the squad through the rear gate before dawn.",
        "The captain called the ship and sent the crew to collect their supplies.",
    ]
    cues = [dict(start=12 * i, end=12 * i + 9.5, text=line) for i, line in enumerate(lines)]
    frames = [dict(level=0.02, motion=4, faces=[], cut=False) for _ in range(36)]
    params = dict(genre="Commentary", length=10, limit=3, brief={"category": "Sports"})
    return rank(frames, cues, len(frames), params | options)


@pytest.mark.parametrize("personalize", [False, True])
def test_legacy_provider_feedback_never_reaches_ranking(personalize):
    baseline = picks(personalize=personalize)
    assert len(baseline) == 3
    assert picks(personalize=personalize, feedback={"Direct start": -45}) == baseline
    supplied = ClipOptions.model_validate(
        {
            "feedback": {"Direct start": 45},
            "creatorRules": ["action"],
            "reviewHistory": {"known": ["x"]},
        }
    )
    assert not {"feedback", "creatorRules", "reviewHistory"}.intersection(supplied.model_dump())


def test_creator_rule_breaks_a_tie_only_when_enabled():
    baseline = picks()
    selected = picks(personalize=True, creatorRules=["action"])
    assert baseline[0]["start"] == 0
    assert selected[0]["start"] == baseline[1]["start"]
    assert 0 < selected[0]["score"] - baseline[1]["score"] <= 5
    assert selected[0]["reason"] != baseline[1]["reason"]
    assert selected[0]["checks"] == baseline[1]["checks"] == []
    assert picks(personalize=False, creatorRules=["action"]) == baseline


def test_creator_rules_are_bounded_and_respect_review_warnings():
    from app.modules.clipping.preferences import CODES, adjust

    row = dict(
        passage="How did our laptop survive the attack? The team won because the code finally worked.",
        start=10,
        end=35,
    )
    for code in CODES:
        assert adjust(row, [code]) > 0
    assert adjust(row, CODES) <= 5
    assert not adjust(row | {"checks": ["Check the ending."]}, CODES)
    assert not adjust(row | {"passage": ""}, CODES)
    assert not adjust(row, ["views", "retention"])


def test_creator_rule_scope_and_replay(studio):
    from sqlalchemy import update

    from app.modules.analytics.public import Observation, Rule
    from app.modules.clipping.preferences import for_job, freeze, rules

    client, a, b = studio

    def settings(owner):
        account, _ = seed(owner, owner)
        with db.workspace(owner), db.Session() as session:
            period = session.get(Niche, owner).profile["learnFrom"]
            return dict(
                personalize=True,
                destination=account,
                genre="Commentary",
                brief={"learnFrom": period},
            )

    first, second = settings(a), settings(b)
    sibling = connect(a, "sibling", "instagram")

    def load(owner, params):
        with db.workspace(owner), db.Session() as session:
            return rules(session, params)

    def ranked(owner):
        params = first if owner == a else second
        return picks(personalize=True, creatorRules=load(owner, params))

    baseline = ranked(b)
    assert ranked(a) == baseline == picks()
    with db.workspace(a), db.Session.begin() as session:
        row = Rule(
            niche_id=a,
            account=first["destination"],
            period=first["brief"]["learnFrom"],
            genre="Commentary",
            code="action",
            active=True,
        )
        session.add(row)

    with db.workspace(a), db.Session() as session:
        snapshot = freeze(session, first | {"asset": "another"})
    frozen_job = first | {"reviewHistory": snapshot}

    def replay(owner):
        with db.workspace(owner), db.Session() as session:
            return for_job(session, frozen_job)["creatorRules"]

    for owner in (b, a):
        with db.workspace(owner), db.Session.begin() as session:
            changed = session.execute(
                update(Observation).values(metrics={"views": 0, "averageViewPercentage": 170})
            )
            assert changed.rowcount == 1
        with db.workspace(a), db.Session() as session:
            assert freeze(session, first | {"asset": "another"}) == snapshot

    assert replay(a) == ["action"]
    assert not replay(b)
    assert load(a, first) == ["action"]
    assert not load(a, first | {"personalize": False})
    assert not load(a, first | {"genre": "Auto"})
    assert not load(a, first | {"destination": ""})
    assert not load(a, first | {"destination": sibling})
    assert not load(a, first | {"destination": second["destination"]})
    assert not load(b, first)
    selected = ranked(a)
    assert selected[0]["start"] == baseline[1]["start"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(ranked, [b, a] * 8)) == [baseline, selected] * 8

    with db.workspace(a), db.Session.begin() as session:
        session.get(Rule, row.id).active = False
    assert ranked(a) == baseline
    assert not replay(a)
    with db.workspace(a), db.Session.begin() as session:
        session.get(Rule, row.id).active = True
        session.add(
            Rule(
                account=None,
                period=first["brief"]["learnFrom"],
                genre="Commentary",
                code="context",
            )
        )
    assert load(a, first | {"destination": ""}) == ["context"]
    assert not load(b, second | {"destination": ""})
    assert client.post(f"/api/v1/niches/{a}/state?action=reset").is_success
    assert ranked(a) == baseline
    assert ranked(b) == baseline
    assert not replay(a)


def test_local_votes_and_endings_do_not_follow_account_or_format_changes(studio):
    from app.modules.assets.public import Asset
    from app.modules.clipping.brief import snapshot
    from app.modules.clipping.preferences import freeze
    from app.modules.clipping.public import Draft
    from app.modules.jobs.public import submit, update
    from app.modules.projects.public import Project

    _, owner, _ = studio
    account = connect(owner, "channel")
    sibling = connect(owner, "profile", "instagram")
    with db.workspace(owner), db.Session.begin() as session:
        params = snapshot(
            session, ClipOptions(personalize=True, destination=account, genre="Gaming")
        )
        for n in range(3):
            asset = Asset(name="recording", digest=str(n) * 64, size=100)
            session.add(asset)
            session.flush()
            project = Project(title="game", asset=asset.id)
            session.add(project)
            session.flush()
            job = submit(session, project.id, "clip", params | {"asset": asset.id})
            update(session, job, "done", "done", 100)
            session.add(
                Draft(
                    project=project.id,
                    job=job.id,
                    decision="keep",
                    info={
                        "genre": "Gaming",
                        "story": {"hook": "Question"},
                        "payoff": "private ending",
                    },
                )
            )
    with db.workspace(owner), db.Session() as session:
        query = params | {"asset": "another"}
        learned = freeze(session, query)
        assert learned["votes"] == [["Gaming", "Question", 5]]
        assert learned["known"] == ["private ending"]
        for change in ({"destination": ""}, {"destination": sibling}, {"genre": "Auto"}):
            unrelated = freeze(session, query | change)
            assert not unrelated["votes"] and not unrelated["known"]
        assert not freeze(session, query | {"personalize": False})


def test_undo_waiting_for_keep_records_the_actual_decision(studio):
    """Force the simultaneous second request to wait for an uncommitted keep."""
    from threading import Event

    from sqlalchemy import event, select

    from app.modules.analytics.public import EditorialEvent
    from app.modules.clipping.public import Draft
    from app.modules.jobs.public import submit
    from app.modules.projects.public import Project

    client, owner, _ = studio
    with db.workspace(owner), db.Session.begin() as session:
        project = Project(title="race")
        session.add(project)
        session.flush()
        job = submit(session, project.id, "clip", {})
        draft = Draft(project=project.id, job=job.id, info={"revision": "old"})
        session.add(draft)

    waiting = Event()

    def lock_requested(conn, cursor, statement, parameters, context, many):
        if "FOR UPDATE" in statement and ("projects" in statement or "drafts" in statement):
            waiting.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with db.workspace(owner), db.Session.begin() as session:
            session.get(Project, project.id, with_for_update=True)
            row = session.get(Draft, draft.id, with_for_update=True)
            row.decision = "keep"
            row.info = {"revision": "new"}
            session.flush()
            event.listen(db.engine, "before_cursor_execute", lock_requested)
            try:
                undo = pool.submit(
                    client.patch,
                    f"/api/v1/drafts/{draft.id}?decision=review",
                    headers={"X-Studio-Niche": owner},
                )
                assert waiting.wait(3)
            finally:
                event.remove(db.engine, "before_cursor_execute", lock_requested)
        undo.result(timeout=5).raise_for_status()
    with db.workspace(owner), db.Session() as session:
        assert session.get(Draft, draft.id).decision == "review"
        saved = session.scalars(select(EditorialEvent).filter_by(draft=draft.id)).one()
        assert saved.action == "review" and saved.features["revision"] == "new"
