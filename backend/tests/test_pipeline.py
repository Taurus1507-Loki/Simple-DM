"""End-to-end (mock Meta) tests of webhook -> outbox -> worker -> delivery."""

import threading
import uuid

from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.integrations.meta.client import MetaError, MetaErrorKind
from app.models import CommentEvent, Delivery, OutboxJob, UsageRecord
from app.services import billing
from app.workers.jobs import drain, run_due_jobs
from tests.conftest import post_comment


def _events():
    with SessionLocal() as db:
        return list(db.scalars(select(CommentEvent).order_by(CommentEvent.received_at)))


def _deliveries():
    with SessionLocal() as db:
        return list(db.scalars(select(Delivery)))


def test_matching_comment_sends_dm_then_public_reply(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    assert post_comment(client, acc["ig_user_id"], media["meta_media_id"], "Link please!").status_code == 200
    drain()
    assert [m.kind for m in meta.sent] == ["private_reply", "public_reply"]
    assert meta.sent[0].text == "Thanks for commenting! Here you go\n\nProduct: https://example.com/item"
    assert meta.sent[1].text == "Sent! Check your DMs"
    ev = _events()[0]
    assert ev.state == "complete"
    usage = client.get("/api/v1/usage").json()
    assert usage["dm_used"] == 1 and usage["dm_reserved"] == 0


def test_unmatched_comment_sends_nothing(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "nice reel, blink")
    drain()
    assert meta.sent == []
    assert _events()[0].skip_reason == "no_keyword_match"


def test_comment_on_other_post_is_skipped(client, meta, setup_rule):
    acc, other = setup_rule["account"], setup_rule["media"][1]
    post_comment(client, acc["ig_user_id"], other["meta_media_id"], "link")
    drain()
    assert meta.sent == [] and _events()[0].skip_reason == "no_active_rule"


def test_self_comment_is_skipped(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "LINK", commenter=acc["ig_user_id"])
    drain()
    assert meta.sent == [] and _events()[0].skip_reason == "self_comment"


def test_redelivered_webhook_does_not_resend(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    for _ in range(5):
        assert post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link",
                            comment_id="same-comment").status_code == 200
    drain()
    assert len([m for m in meta.sent if m.kind == "private_reply"]) == 1
    assert len(_events()) == 1
    assert client.get("/api/v1/dashboard").json()["totals"]["duplicates_prevented"] == 4


def test_one_dm_per_commenter_per_post(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link", commenter="fan_9")
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "price?", commenter="fan_9")
    drain()
    assert len([m for m in meta.sent if m.kind == "private_reply"]) == 1
    assert sorted(e.skip_reason or "" for e in _events()) == ["", "duplicate_recipient"]


def test_bulk_duplicate_replay(client, meta, setup_rule):
    """1,000 webhook deliveries covering 50 unique comments from 25 commenters => 25 DMs."""
    acc, media = setup_rule["account"], setup_rule["media"][0]
    for i in range(1000):
        n = i % 50
        post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link", commenter=f"fan_{n % 25}",
                     comment_id=f"comment_{n}")
    drain(max_rounds=200)
    assert len([m for m in meta.sent if m.kind == "private_reply"]) == 25
    assert len(_events()) == 50


def test_paused_rule_does_not_send(client, meta, setup_rule):
    acc, media, rule = setup_rule["account"], setup_rule["media"][0], setup_rule["rule"]
    client.post(f"/api/v1/rules/{rule['id']}/pause")
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    assert meta.sent == []


def test_rate_limit_retries_then_succeeds(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    meta.fail_next.append(MetaError(MetaErrorKind.RATE_LIMITED, "slow down", 429, "4", retry_after=0))
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    d = [d for d in _deliveries() if d.action == "private_reply"][0]
    assert d.state == "retry_wait" and meta.sent == []
    with SessionLocal() as db:  # fast-forward the backoff
        db.execute(update(Delivery).values(next_attempt_at=None))
        from app.core.db import utcnow

        db.execute(update(OutboxJob).values(due_at=utcnow()))
        db.commit()
    drain()
    assert [m.kind for m in meta.sent] == ["private_reply", "public_reply"]
    d = [d for d in _deliveries() if d.action == "private_reply"][0]
    assert d.state == "accepted" and d.attempts == 2


def test_permanent_failure_releases_credit_and_skips_public_reply(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    meta.fail_next.append(MetaError(MetaErrorKind.PERMANENT, "already replied", 400, "10900"))
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    states = {d.action: d.state for d in _deliveries()}
    assert states == {"private_reply": "failed", "public_reply": "skipped"}
    assert meta.sent == []  # never "check your DM" when the DM failed
    u = client.get("/api/v1/usage").json()
    assert u["dm_used"] == 0 and u["dm_reserved"] == 0


def test_ambiguous_timeout_is_not_resent(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    meta.fail_next.append(MetaError(MetaErrorKind.AMBIGUOUS, "read timeout"))
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    states = {d.action: d.state for d in _deliveries()}
    assert states == {"private_reply": "unknown", "public_reply": "skipped"}
    assert client.get("/api/v1/usage").json()["dm_reserved"] == 1  # held until reconciled


def test_auth_error_flags_account_for_reconnect(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    meta.fail_next.append(MetaError(MetaErrorKind.AUTH, "token expired", 401, "190"))
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    a = client.get("/api/v1/accounts").json()[0]
    assert a["status"] == "reauth_required" and a["health"] == "reconnect_required"


def test_crash_during_send_marks_unknown(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    # Simulate: phase A done, worker died after marking SENDING.
    from app.services.processor import _phase_a  # noqa: F401  (documented internal)

    with SessionLocal() as db:
        ev = db.scalar(select(CommentEvent))
        from app.integrations.meta.client import get_meta_client
        from app.models import InstagramAccount
        from app.services.processor import _phase_a as phase_a

        phase_a(db, ev, db.get(InstagramAccount, ev.ig_account_id))
        db.execute(update(Delivery).where(Delivery.action == "private_reply").values(state="sending"))
        db.commit()
        assert get_meta_client() is meta
    drain()
    assert meta.sent == []
    assert {d.action: d.state for d in _deliveries()}["private_reply"] == "unknown"


def test_quota_exhausted_skips_with_reason(client, meta, setup_rule):
    acc, media = setup_rule["account"], setup_rule["media"][0]
    with SessionLocal() as db:
        ws = uuid.UUID(client.get("/api/v1/workspace").json()["id"])
        u = billing.current_usage(db, ws)
        u.used = u.dm_limit
        db.commit()
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    drain()
    assert meta.sent == [] and _events()[0].skip_reason == "quota_exhausted"


def test_concurrent_reservations_never_overspend(client, setup_rule):
    with SessionLocal() as db:
        ws = uuid.UUID(client.get("/api/v1/workspace").json()["id"])
        u = billing.current_usage(db, ws)
        u.dm_limit, u.used, u.reserved = 10, 0, 0
        db.commit()
        uid = u.id
    wins = []
    lock = threading.Lock()

    def worker():
        for _ in range(10):
            with SessionLocal() as db:
                ok = billing.reserve_credit(db, uid)
                db.commit()
            with lock:
                wins.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(wins) == 10
    with SessionLocal() as db:
        assert db.get(UsageRecord, uid).reserved == 10


def test_kill_switch_holds_sends(client, meta, setup_rule):
    from app.services.platform import set_setting

    with SessionLocal() as db:
        set_setting(db, "sending_enabled", {"enabled": False})
        db.commit()
    acc, media = setup_rule["account"], setup_rule["media"][0]
    post_comment(client, acc["ig_user_id"], media["meta_media_id"], "link")
    run_due_jobs()
    assert meta.sent == []
    with SessionLocal() as db:
        assert db.scalar(select(OutboxJob)).state == "pending"


def test_expired_reply_window_is_skipped(client, meta, setup_rule):
    import json

    from app.core.config import get_settings
    from app.integrations.meta.webhooks import build_comment_payload, sign

    acc, media = setup_rule["account"], setup_rule["media"][0]
    old = 1_000_000_000  # 2001
    raw = json.dumps(build_comment_payload(acc["ig_user_id"], media["meta_media_id"], "old1", "f", "f", "link",
                                           time=old)).encode()
    client.post("/webhooks/meta", content=raw,
                headers={"X-Hub-Signature-256": sign(raw, get_settings().meta_app_secret)})
    drain()
    assert meta.sent == [] and _events()[0].skip_reason == "reply_window_expired"


def test_dm_only_and_public_only_modes(client, meta, setup_rule):
    from tests.conftest import create_rule

    acc, media = setup_rule["account"], setup_rule["media"]
    client.post(f"/api/v1/rules/{setup_rule['rule']['id']}/pause")  # free plan: 2 active automations
    create_rule(client, media[1]["id"], name="DM only", reply_enabled=False, reply_variations=[])
    create_rule(client, media[2]["id"], name="Reply only", dm_enabled=False, dm_message="",
                link_url=None, reply_variations=["Thanks!"])
    post_comment(client, acc["ig_user_id"], media[1]["meta_media_id"], "link", commenter="a")
    post_comment(client, acc["ig_user_id"], media[2]["meta_media_id"], "link", commenter="b")
    drain()
    assert sorted(m.kind for m in meta.sent) == ["private_reply", "public_reply"]
    assert client.get("/api/v1/usage").json()["dm_used"] == 2
