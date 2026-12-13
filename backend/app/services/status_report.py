"""
The owner's own status email and the automatic retry of failed scheduled answers.
Both run from the scheduler tick (every 15 minutes).

Status email, to the owner only (emails to other users stay off either way):
- Gmail, from you to you: set GMAIL_ADDRESS and GMAIL_APP_PASSWORD (a Google App
  Password, not your normal password). It is sent through smtp.gmail.com to
  STATUS_EMAIL_TO, or to GMAIL_ADDRESS itself when that is not set.
- Otherwise Resend: set STATUS_EMAIL_TO and RESEND_API_KEY. Without a domain verified
  in Resend the sender is onboarding@resend.dev, which Resend only delivers to the
  address the Resend account was made with.
It is sent when today's
numbers changed and STATUS_EMAIL_EVERY_MINUTES (default 60, 0 = every change) have
passed since the last one, and straight away once the day is finished.

Automatic retry: a scheduled cycle's failed answers are run again on the engine they
failed on, AUTO_RETRY_AFTER_MINUTES (default 30) after the last attempt started, up
to AUTO_RETRY_MAX_ATTEMPTS (default 2, 0 turns it off) per brand per day. At most one
brand is retried per tick, so retries stay spaced out.
"""
import os
import smtplib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app import models
from app.core import email
from app.logger import logger

IN_PROGRESS = ("queued", "running")
STATE_KEY = "status_email"
DEFAULT_SENDER = "Prompt Pulse <onboarding@resend.dev>"


def _int_env(name: str, default: int) -> int:
    try:
        return max(int(os.getenv(name, str(default))), 0)
    except ValueError:
        return default


def report_tz() -> ZoneInfo:
    return ZoneInfo(os.getenv("STATUS_EMAIL_TIMEZONE", "").strip() or "Asia/Calcutta")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _local(naive_utc: datetime) -> datetime:
    return naive_utc.replace(tzinfo=timezone.utc).astimezone(report_tz())


def _day_bounds(now: datetime) -> tuple[datetime, datetime, date]:
    """Today in the report time zone, as naive UTC [start, end)."""
    today = _local(now).date()
    start = datetime.combine(today, time(0), tzinfo=report_tz()).astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1), today


def _slot_today(schedule: dict, today: date) -> datetime | None:
    """Naive UTC time of a daily schedule's slot that falls on `today` (report time zone)."""
    if not schedule.get("enabled") or schedule.get("frequency") != "daily":
        return None
    tz = ZoneInfo(schedule.get("timezone") or "UTC")
    hour, minute = (int(x) for x in (schedule.get("time") or "09:00").split(":"))
    for offset in (-1, 0, 1):
        slot = datetime.combine(today + timedelta(days=offset), time(hour, minute), tzinfo=tz)
        if slot.astimezone(report_tz()).date() == today:
            return slot.astimezone(timezone.utc).replace(tzinfo=None)
    return None


def _kind(cycle: models.TrackingCycle) -> str:
    options = cycle.options or {}
    if options.get("auto_retry"):
        return "auto_retry"
    if options.get("retry"):
        return "manual_retry"
    if options.get("scheduled"):
        return "scheduled"
    return "manual"


# ── Today's numbers ────────────────────────────────────────────────────────────

@dataclass
class Attempt:
    kind: str
    status: str
    ok: int
    failed: int
    total: int
    at: datetime


@dataclass
class BrandStatus:
    project_id: int
    brand: str
    slot: datetime | None
    state: str  # done, running, waiting, missed
    run: Attempt | None = None
    retries: list[Attempt] = field(default_factory=list)
    still_failing: int = 0
    note: str = ""


def _attempt(c: models.TrackingCycle) -> Attempt:
    return Attempt(_kind(c), c.status, c.completed_runs or 0, c.failed_runs or 0, c.total_runs or 0, c.created_at)


def _failed_today(db: Session, cycle_ids: list[int]) -> list[int]:
    if not cycle_ids:
        return []
    E, B = models.PromptExecution, models.TrackingBatch
    return [
        i for (i,) in db.query(E.id).join(B, B.id == E.batch_id).filter(B.cycle_id.in_(cycle_ids), E.status == "failed")
    ]


def _still_failing(db: Session, project_id: int, cycle_ids: list[int]) -> dict[str, list[int]]:
    """Engine -> prompts that failed today and have not succeeded on that engine since."""
    from app.api.runs import failed_pairs  # the same rule as the "Retry failed runs" button

    ids = _failed_today(db, cycle_ids)
    return failed_pairs(db, project_id, ids) if ids else {}


def todays_status(db: Session, now: datetime | None = None) -> list[BrandStatus]:
    now = now or _utcnow()
    start, end, today = _day_bounds(now)
    out = []
    for settings in db.query(models.ProjectSettings).filter(models.ProjectSettings.schedule.isnot(None)).all():
        project = db.get(models.Project, settings.project_id)
        if project is None:
            continue
        try:
            slot = _slot_today(settings.schedule or {}, today)
        except Exception:
            slot = None
        cycles = (
            db.query(models.TrackingCycle)
            .filter(models.TrackingCycle.project_id == project.id,
                    models.TrackingCycle.created_at >= start, models.TrackingCycle.created_at < end)
            .order_by(models.TrackingCycle.created_at.asc(), models.TrackingCycle.id.asc())
            .all()
        )
        scheduled = [c for c in cycles if _kind(c) == "scheduled"]
        if slot is None and not scheduled:
            continue  # not a daily schedule and nothing ran today
        run = scheduled[-1] if scheduled else None
        retries = [c for c in cycles if _kind(c) in ("auto_retry", "manual_retry") and (run is None or c.created_at >= run.created_at)]
        status = BrandStatus(project.id, project.brand_name, slot, "waiting")
        if run is not None:
            status.run = _attempt(run)
            status.retries = [_attempt(c) for c in retries]
            busy = any(c.status in IN_PROGRESS for c in [run, *retries])
            status.state = "running" if busy else "done"
            status.still_failing = sum(len(v) for v in _still_failing(db, project.id, [run.id, *[c.id for c in retries]]).values())
        elif slot is not None and slot <= now:
            status.state = "missed"
            status.note = settings.schedule_status or ""
        out.append(status)
    out.sort(key=lambda s: (s.slot or s.run.at if (s.slot or s.run) else now, s.brand))
    return out


# ── The email ──────────────────────────────────────────────────────────────────

def _t(naive_utc: datetime | None) -> str:
    return _local(naive_utc).strftime("%I:%M %p").lstrip("0") if naive_utc else "?"


def _brand_line(s: BrandStatus) -> str:
    if s.state == "waiting":
        return f"{s.brand}: waiting, runs at {_t(s.slot)}"
    if s.state == "missed":
        return f"{s.brand}: did not run at {_t(s.slot)}" + (f" ({s.note})" if s.note else "")
    r = s.run
    line = f"{s.brand}: ran at {_t(r.at)}, {r.ok} ok, {r.failed} failed"
    if r.status in IN_PROGRESS:
        line = f"{s.brand}: running since {_t(r.at)}, {r.ok} ok, {r.failed} failed so far of {r.total}"
    for a in s.retries:
        who = "auto retry" if a.kind == "auto_retry" else "you retried"
        state = " (running)" if a.status in IN_PROGRESS else ""
        line += f"; {who} at {_t(a.at)}: {a.ok} fixed, {a.failed} failed again{state}"
    if r.failed and s.state == "done":
        line += "; all fixed now" if not s.still_failing else f"; {s.still_failing} still failing"
    return line


def compose(statuses: list[BrandStatus], now: datetime) -> tuple[str, str, dict]:
    count = {k: sum(1 for s in statuses if s.state == k) for k in ("done", "running", "waiting", "missed")}
    ran = [s for s in statuses if s.run]
    ok = sum(s.run.ok for s in ran)
    failed = sum(s.run.failed for s in ran)
    retried = sum(1 for s in ran if s.retries)
    still = sum(s.still_failing for s in ran)
    parts = [f"{count['done']} of {len(statuses)} brands done"]
    if count["running"]:
        parts.append(f"{count['running']} running")
    if count["waiting"]:
        parts.append(f"{count['waiting']} waiting")
    if count["missed"]:
        parts.append(f"{count['missed']} did not run")
    summary = ", ".join(parts)
    answers = f"Answers: {ok} ok, {failed} failed on the first try."
    if failed:
        answers += f" Retried on {retried} brand(s); {still} still failing." if retried else f" {still} still failing, not retried yet."
    subject = f"Prompt Pulse {_local(now).day} {_local(now):%b}: {summary}" + (f", {still} failing" if still else "")
    lines = [line for line in (_brand_line(s) for s in statuses)]
    text = "\n".join([f"Status at {_t(now)} (India time)", "", summary + ".", answers, "", *lines])
    html_body = email.layout(f"Status at {_t(now)}", [summary + ".", answers, *lines])
    fingerprint = {
        "day": str(_local(now).date()),
        "brands": [[s.project_id, s.state, s.run.ok if s.run else None, s.run.failed if s.run else None,
                    [[a.ok, a.failed, a.status] for a in s.retries], s.still_failing] for s in statuses],
    }
    return subject, text + "\n", {"html": html_body, "fingerprint": fingerprint,
                                  "finished": bool(statuses) and count["running"] == 0 and count["waiting"] == 0}


def _gmail() -> tuple[str, str] | None:
    address = os.getenv("GMAIL_ADDRESS", "").strip()
    password = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    return (address, password) if address and password else None


def recipient() -> str:
    gmail = _gmail()
    return os.getenv("STATUS_EMAIL_TO", "").strip() or (gmail[0] if gmail else "")


def _send_gmail(address: str, password: str, to: str, subject: str, text: str, html_body: str) -> bool:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = f"Prompt Pulse <{address}>", to, subject
    message.set_content(text)
    message.add_alternative(html_body, subtype="html")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
            smtp.login(address, password)
            smtp.send_message(message)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        logger.error(f"[STATUS-EMAIL] Gmail refused '{subject}': {exc}")
        return False


def _deliver(to: str, subject: str, text: str, html_body: str) -> bool:
    gmail = _gmail()
    if gmail:
        return _send_gmail(*gmail, to, subject, text, html_body)
    sender = os.getenv("STATUS_EMAIL_FROM", "").strip() or os.getenv("EMAIL_FROM", "").strip() or DEFAULT_SENDER
    return email.send(to, subject, text, html_body, sender=sender)


def maybe_send(db: Session, now: datetime | None = None) -> bool:
    """Sends the status email if something changed and it is time. Returns whether it sent."""
    to = recipient()
    if not to or not (_gmail() or os.getenv("RESEND_API_KEY", "").strip()):
        return False
    now = now or _utcnow()
    statuses = todays_status(db, now)
    if not any(s.run for s in statuses):
        return False  # nothing has run today yet
    subject, text, extra = compose(statuses, now)
    state = db.get(models.SystemState, STATE_KEY)
    last = dict(state.value) if state and state.value else {}
    if last.get("fingerprint") == extra["fingerprint"]:
        return False
    every = timedelta(minutes=_int_env("STATUS_EMAIL_EVERY_MINUTES", 60))
    last_sent = datetime.fromisoformat(last["sent_at"]) if last.get("sent_at") else None
    same_day = last.get("fingerprint", {}).get("day") == extra["fingerprint"]["day"]
    if last_sent and same_day and now - last_sent < every and not extra["finished"]:
        return False
    if not _deliver(to, subject, text, extra["html"]):
        return False
    if state is None:
        state = models.SystemState(key=STATE_KEY, value={})
        db.add(state)
    state.value = {"sent_at": now.isoformat(timespec="seconds"), "fingerprint": extra["fingerprint"]}
    db.commit()
    return True


# ── Automatic retry ────────────────────────────────────────────────────────────

def auto_retry_failed(db: Session, background_tasks, now: datetime | None = None) -> list[int]:
    """Starts at most one retry cycle for a brand whose scheduled answers failed today."""
    from app.services import cycles, scheduler

    attempts_allowed = _int_env("AUTO_RETRY_MAX_ATTEMPTS", 2)
    if attempts_allowed == 0:
        return []
    now = now or _utcnow()
    wait = timedelta(minutes=_int_env("AUTO_RETRY_AFTER_MINUTES", 30))
    start, end, _ = _day_bounds(now)
    for settings in db.query(models.ProjectSettings).filter(models.ProjectSettings.schedule.isnot(None)).all():
        todays = (
            db.query(models.TrackingCycle)
            .filter(models.TrackingCycle.project_id == settings.project_id,
                    models.TrackingCycle.created_at >= start, models.TrackingCycle.created_at < end)
            .order_by(models.TrackingCycle.created_at.asc(), models.TrackingCycle.id.asc())
            .all()
        )
        scheduled = [c for c in todays if _kind(c) == "scheduled"]
        if not scheduled:
            continue
        run = scheduled[-1]
        later = [c for c in todays if c.created_at >= run.created_at and _kind(c) in ("auto_retry", "manual_retry")]
        if any(c.status in IN_PROGRESS for c in todays):
            continue
        if sum(1 for c in later if _kind(c) == "auto_retry") >= attempts_allowed:
            continue
        if max(c.created_at for c in [run, *later]) > now - wait:
            continue
        plan = _still_failing(db, settings.project_id, [run.id, *[c.id for c in later]])
        if not plan:
            continue
        project = db.get(models.Project, settings.project_id)
        owner = db.get(models.User, project.owner_id) if project and project.owner_id else None
        usable, keys, reason = scheduler.runnable_engines(db, owner, list(plan))
        plan = {e: plan[e] for e in usable}
        if not plan or reason:
            continue
        attempt = sum(1 for c in later if _kind(c) == "auto_retry") + 1
        cycle, _ = cycles.start_cycle(
            db, project, engines=list(plan), prompt_ids=[], rounds=1, keys=keys, trial_user_id=None,
            background_tasks=background_tasks, prompts_by_engine=plan,
            options={"scheduled": True, "auto_retry": attempt},
        )
        logger.info(f"[AUTO-RETRY] {project.brand_name}: cycle #{cycle.id}, {sum(len(v) for v in plan.values())} answers, try {attempt}")
        return [cycle.id]  # one brand per tick keeps retries spaced out
    return []
