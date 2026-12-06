import uuid
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, CurrentTenant
from app.core.db import utcnow
from app.models import (
    AutomationKeyword,
    AutomationRule,
    CommentEvent,
    CommentReplyTemplate,
    Delivery,
    DmTemplate,
    InstagramAccount,
    InstagramMedia,
)
from app.services.audit import audit
from app.services.billing import count_active_rules, get_entitlement
from app.services.matching import (
    MAX_KEYWORD_LENGTH,
    MAX_KEYWORDS,
    CommentSpec,
    MatchMode,
    RuleSpec,
    TriggerType,
    evaluate,
    normalize_keyword,
    render_dm,
)

router = APIRouter(prefix="/api/v1/rules", tags=["automations"])

MAX_DM_LENGTH = 1000


def _validate_link(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    url = url.strip()
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.netloc or len(url) > 2000 or any(c.isspace() for c in url):
        raise ValueError("Link must be a valid http(s) URL")
    return url


class RuleBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    trigger_type: Literal["keyword", "any"] = "keyword"
    match_mode: Literal["exact", "whole_word", "contains"] = "whole_word"
    keywords: list[str] = Field(default_factory=list, max_length=MAX_KEYWORDS)
    dm_enabled: bool = True
    dm_message: str = Field(default="", max_length=MAX_DM_LENGTH)
    link_url: str | None = None
    link_label: str | None = Field(default=None, max_length=80)
    reply_enabled: bool = False
    reply_variations: list[str] = Field(default_factory=list, max_length=10)
    dedupe_scope: Literal["per_media", "per_comment"] = "per_media"

    @field_validator("keywords")
    @classmethod
    def _keywords(cls, v: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for kw in v:
            kw = kw.strip()
            if not kw:
                continue
            if len(kw) > MAX_KEYWORD_LENGTH:
                raise ValueError(f"Keywords must be at most {MAX_KEYWORD_LENGTH} characters")
            seen.setdefault(normalize_keyword(kw), kw)
        return list(seen.values())

    @field_validator("reply_variations")
    @classmethod
    def _replies(cls, v: list[str]) -> list[str]:
        out = [r.strip() for r in v if r.strip()]
        if any(len(r) > 300 for r in out):
            raise ValueError("Public replies must be at most 300 characters")
        return out

    @field_validator("link_url")
    @classmethod
    def _link(cls, v: str | None) -> str | None:
        return _validate_link(v)

    @model_validator(mode="after")
    def _consistency(self) -> "RuleBody":
        if self.trigger_type == "keyword" and not self.keywords:
            raise ValueError("Add at least one keyword, or choose 'any comment'")
        if not (self.dm_enabled or self.reply_enabled):
            raise ValueError("Enable the private DM, the public reply, or both")
        if self.dm_enabled and not self.dm_message.strip():
            raise ValueError("Write the DM message")
        if self.reply_enabled and not self.reply_variations:
            raise ValueError("Add at least one public reply")
        if self.dm_enabled and len(render_dm(self.dm_message, self.link_url, self.link_label)) > MAX_DM_LENGTH:
            raise ValueError(f"DM including the link must be at most {MAX_DM_LENGTH} characters")
        return self


class RuleCreate(RuleBody):
    media_id: uuid.UUID
    activate: bool = True


class PreviewIn(RuleBody):
    test_comment: str = Field(default="", max_length=2200)


def _apply(db: DB, rule: AutomationRule, body: RuleBody, workspace_id: uuid.UUID) -> None:
    rule.name = body.name.strip()
    rule.trigger_type = body.trigger_type
    rule.match_mode = body.match_mode
    rule.dm_enabled = body.dm_enabled
    rule.reply_enabled = body.reply_enabled
    rule.dedupe_scope = body.dedupe_scope
    rule.keywords.clear()
    rule.reply_templates.clear()
    db.flush()
    for kw in (body.keywords if body.trigger_type == "keyword" else []):
        rule.keywords.append(AutomationKeyword(workspace_id=workspace_id, keyword=kw,
                                               normalized=normalize_keyword(kw)))
    for i, text in enumerate(body.reply_variations):
        rule.reply_templates.append(CommentReplyTemplate(workspace_id=workspace_id, text=text, position=i))
    if body.dm_message.strip():
        if rule.dm_template is None:
            rule.dm_template = DmTemplate(workspace_id=workspace_id, message=body.dm_message.strip())
        rule.dm_template.message = body.dm_message.strip()
        rule.dm_template.link_url = body.link_url
        rule.dm_template.link_label = (body.link_label or "").strip() or None
    elif rule.dm_template is not None:
        rule.dm_template = None


def _stats(db: DB, rule_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    if not rule_ids:
        return {}
    out: dict[uuid.UUID, dict] = {
        rid: {"matched": 0, "skipped": 0, "dms_sent": 0, "dms_failed": 0, "replies_sent": 0} for rid in rule_ids
    }
    ev = db.execute(
        select(CommentEvent.rule_id,
               func.sum(case((CommentEvent.state.in_(("matched", "complete", "failed")), 1), else_=0)),
               func.sum(case((CommentEvent.state == "skipped", 1), else_=0)))
        .where(CommentEvent.rule_id.in_(rule_ids)).group_by(CommentEvent.rule_id)
    )
    for rid, matched, skipped in ev:
        out[rid]["matched"], out[rid]["skipped"] = int(matched or 0), int(skipped or 0)
    dl = db.execute(
        select(Delivery.rule_id, Delivery.action, Delivery.state, func.count())
        .where(Delivery.rule_id.in_(rule_ids)).group_by(Delivery.rule_id, Delivery.action, Delivery.state)
    )
    for rid, action, st, n in dl:
        if action == "private_reply" and st == "accepted":
            out[rid]["dms_sent"] += n
        elif action == "private_reply" and st in ("failed", "unknown"):
            out[rid]["dms_failed"] += n
        elif action == "public_reply" and st == "accepted":
            out[rid]["replies_sent"] += n
    return out


def rule_out(rule: AutomationRule, media: InstagramMedia | None, account: InstagramAccount | None,
             stats: dict | None = None) -> dict:
    return {
        "id": str(rule.id),
        "name": rule.name,
        "status": rule.status,
        "paused_reason": rule.paused_reason,
        "trigger_type": rule.trigger_type,
        "match_mode": rule.match_mode,
        "keywords": [k.keyword for k in rule.keywords],
        "dm_enabled": rule.dm_enabled,
        "dm_message": rule.dm_template.message if rule.dm_template else "",
        "link_url": rule.dm_template.link_url if rule.dm_template else None,
        "link_label": rule.dm_template.link_label if rule.dm_template else None,
        "reply_enabled": rule.reply_enabled,
        "reply_variations": [t.text for t in rule.reply_templates],
        "dedupe_scope": rule.dedupe_scope,
        "revision": rule.revision,
        "created_at": rule.created_at,
        "updated_at": rule.updated_at,
        "media": {
            "id": str(media.id), "caption": media.caption, "thumbnail_url": media.thumbnail_url,
            "media_product_type": media.media_product_type, "permalink": media.permalink,
        } if media else None,
        "account": {"id": str(account.id), "username": account.username, "status": account.status,
                    "is_mock": account.is_mock} if account else None,
        "stats": stats or {},
    }


def _get_rule(db: DB, tenant_id: uuid.UUID, rule_id: uuid.UUID) -> AutomationRule:
    rule = db.scalar(select(AutomationRule).where(AutomationRule.id == rule_id,
                                                  AutomationRule.workspace_id == tenant_id))
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Automation not found")
    return rule


def _full(db: DB, rule: AutomationRule) -> dict:
    return rule_out(rule, db.get(InstagramMedia, rule.media_id), db.get(InstagramAccount, rule.ig_account_id),
                    _stats(db, [rule.id]).get(rule.id))


def _activate(db: DB, rule: AutomationRule, tenant_id: uuid.UUID) -> None:
    account = db.get(InstagramAccount, rule.ig_account_id)
    if account is None or account.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Reconnect the Instagram account before activating")
    if rule.status == "active":
        return
    ent = get_entitlement(db, tenant_id)
    if count_active_rules(db, tenant_id) >= ent.effective_plan.active_rule_limit:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED,
            f"Your {ent.effective_plan.name} plan allows {ent.effective_plan.active_rule_limit} active "
            "automations. Pause one or upgrade.",
        )
    conflict = db.scalar(select(AutomationRule).where(AutomationRule.media_id == rule.media_id,
                                                      AutomationRule.status == "active",
                                                      AutomationRule.id != rule.id))
    if conflict:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"'{conflict.name}' is already active on this post. Pause it first.")
    rule.status = "active"
    rule.paused_reason = None
    rule.activated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:  # concurrent activation race caught by partial unique index
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Another automation is already active on this post") from exc


@router.get("")
def list_rules(tenant: CurrentTenant, db: DB, status_filter: str | None = None) -> list[dict]:
    q = select(AutomationRule).where(AutomationRule.workspace_id == tenant.id,
                                     AutomationRule.status != "archived")
    if status_filter in ("active", "paused"):
        q = q.where(AutomationRule.status == status_filter)
    rules = list(db.scalars(q.order_by(AutomationRule.created_at.desc())))
    stats = _stats(db, [r.id for r in rules])
    media = {m.id: m for m in db.scalars(select(InstagramMedia).where(
        InstagramMedia.id.in_([r.media_id for r in rules])))} if rules else {}
    accounts = {a.id: a for a in db.scalars(select(InstagramAccount).where(
        InstagramAccount.workspace_id == tenant.id))}
    return [rule_out(r, media.get(r.media_id), accounts.get(r.ig_account_id), stats.get(r.id)) for r in rules]


@router.post("", status_code=201)
def create_rule(body: RuleCreate, tenant: CurrentTenant, db: DB) -> dict:
    media = db.scalar(select(InstagramMedia).where(InstagramMedia.id == body.media_id,
                                                   InstagramMedia.workspace_id == tenant.id))
    if media is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    rule = AutomationRule(workspace_id=tenant.id, ig_account_id=media.ig_account_id, media_id=media.id,
                          name=body.name, trigger_type=body.trigger_type, status="paused")
    db.add(rule)
    db.flush()
    _apply(db, rule, body, tenant.id)
    if body.activate:
        _activate(db, rule, tenant.id)
    audit(db, "rule.created", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="rule", target_id=rule.id)
    db.commit()
    return _full(db, rule)


@router.post("/preview")
def preview(body: PreviewIn, tenant: CurrentTenant) -> dict:
    """Render messages and test matching. Never sends anything."""
    dm = render_dm(body.dm_message, body.link_url, body.link_label) if body.dm_enabled else None
    match = None
    if body.test_comment:
        r = evaluate(
            RuleSpec("preview", TriggerType(body.trigger_type), MatchMode(body.match_mode), tuple(body.keywords)),
            CommentSpec("me", "preview", "c", "someone", body.test_comment),
        )
        match = {"matched": r.matched, "reason": r.reason.value if r.reason else None, "keyword": r.keyword}
    return {"dm_text": dm, "public_replies": body.reply_variations if body.reply_enabled else [],
            "match": match}


@router.get("/{rule_id}")
def get_rule(rule_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    return _full(db, _get_rule(db, tenant.id, rule_id))


@router.patch("/{rule_id}")
def update_rule(rule_id: uuid.UUID, body: RuleBody, tenant: CurrentTenant, db: DB) -> dict:
    rule = _get_rule(db, tenant.id, rule_id)
    _apply(db, rule, body, tenant.id)
    rule.revision += 1
    audit(db, "rule.updated", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="rule", target_id=rule.id, revision=rule.revision)
    db.commit()
    return _full(db, rule)


@router.post("/{rule_id}/activate")
def activate_rule(rule_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    rule = _get_rule(db, tenant.id, rule_id)
    _activate(db, rule, tenant.id)
    audit(db, "rule.activated", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="rule", target_id=rule.id)
    db.commit()
    return _full(db, rule)


@router.post("/{rule_id}/pause")
def pause_rule(rule_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    rule = _get_rule(db, tenant.id, rule_id)
    rule.status = "paused"
    rule.paused_reason = "user"
    audit(db, "rule.paused", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="rule", target_id=rule.id)
    db.commit()
    return _full(db, rule)


@router.post("/{rule_id}/duplicate", status_code=201)
def duplicate_rule(rule_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    src = _get_rule(db, tenant.id, rule_id)
    copy = AutomationRule(workspace_id=tenant.id, ig_account_id=src.ig_account_id, media_id=src.media_id,
                          name=f"{src.name} (copy)"[:120], trigger_type=src.trigger_type, status="paused")
    db.add(copy)
    db.flush()
    _apply(db, copy, RuleBody(
        name=copy.name, trigger_type=src.trigger_type, match_mode=src.match_mode,
        keywords=[k.keyword for k in src.keywords], dm_enabled=src.dm_enabled,
        dm_message=src.dm_template.message if src.dm_template else "",
        link_url=src.dm_template.link_url if src.dm_template else None,
        link_label=src.dm_template.link_label if src.dm_template else None,
        reply_enabled=src.reply_enabled, reply_variations=[t.text for t in src.reply_templates],
        dedupe_scope=src.dedupe_scope,
    ), tenant.id)
    db.commit()
    return _full(db, copy)


@router.delete("/{rule_id}")
def delete_rule(rule_id: uuid.UUID, tenant: CurrentTenant, db: DB) -> dict:
    rule = _get_rule(db, tenant.id, rule_id)
    audit(db, "rule.deleted", workspace_id=tenant.id, actor_user_id=tenant.user.id,
          target_type="rule", target_id=rule.id, name=rule.name)
    db.delete(rule)
    db.commit()
    return {"ok": True}
