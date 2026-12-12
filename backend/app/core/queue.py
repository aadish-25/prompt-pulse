"""
Where queued answers run.

- "inline" (default): in a thread of this process, after the response is sent.
  Right for local development and long-running servers (Render, Railway, a VM).
- "qstash": each answer is one message to Upstash QStash, which calls
  POST /api/internal/tasks/answer for it, retries on failure and limits how many
  run at once. Every call is a short request, so serverless time limits (Vercel)
  no longer cut cycles off, and nothing here depends on the host.

QStash is Upstash's HTTP message queue and scheduler. It is a separate product
from Upstash Redis, though both live in the same Upstash account.

Set QSTASH_TOKEN, QSTASH_CURRENT_SIGNING_KEY, QSTASH_NEXT_SIGNING_KEY and
PUBLIC_API_URL to turn it on.
"""
import base64
import hashlib
import json
import os

import httpx
import jwt
from fastapi import HTTPException, Request

from app.core import secrets_box
from app.logger import logger
from app.trial import Credentials

ANSWER_TASK_PATH = "/api/internal/tasks/answer"
CRON_TICK_PATH = "/api/internal/cron/tick"


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def mode() -> str:
    if _env("QSTASH_TOKEN") and _env("QSTASH_CURRENT_SIGNING_KEY") and _env("PUBLIC_API_URL"):
        return "qstash"
    return "inline"


def public_url(path: str) -> str:
    return _env("PUBLIC_API_URL").rstrip("/") + path


# ── Carrying keys through the queue ────────────────────────────────────────────
# Task messages pass through Upstash, so provider keys in them are encrypted.

def seal_credentials(keys) -> str | None:
    """Encodes keys + trial flag for a task message. None if keys exist but can't be encrypted."""
    payload = json.dumps({"keys": dict(keys or {}), "trial": bool(getattr(keys, "trial", False))})
    if keys and not secrets_box.is_configured():
        return None
    if not secrets_box.is_configured():
        return "plain:" + payload  # no keys inside, only the trial flag
    return "sealed:" + secrets_box.encrypt(payload)


def open_credentials(blob: str | None) -> Credentials:
    if not blob:
        return Credentials()
    if blob.startswith("plain:"):
        data = json.loads(blob[len("plain:"):])
        if data.get("keys"):
            raise HTTPException(400, "Unencrypted keys are not accepted")
    elif blob.startswith("sealed:"):
        plain = secrets_box.decrypt(blob[len("sealed:"):])
        if plain is None:
            raise HTTPException(400, "Task credentials can't be read")
        data = json.loads(plain)
    else:
        raise HTTPException(400, "Unknown credentials format")
    return Credentials(data.get("keys") or {}, trial=bool(data.get("trial")))


# ── Dispatch ───────────────────────────────────────────────────────────────────

# Providers whose free plan takes very little per minute get one QStash queue of
# their own, shared by every cycle. Groq's free gpt-oss-120b allows 8,000 tokens a
# minute, about one search answer, so a brand's 5 ChatGPT answers at once sent most
# to the fallback (Dec 12, 2026).
PACED_PROVIDERS = {"GROQ": ("paced-groq", "parallelism=1, rate=1, period=60s")}


def _paced(execution_ids) -> dict[int, tuple[str, str]]:
    """Flow-control key and value for each answer whose provider is paced."""
    try:
        from app import db
        from app.config import current_model
        from app.models import PromptExecution

        session = db.SessionLocal()
        try:
            rows = (
                session.query(PromptExecution.id, PromptExecution.model)
                .filter(PromptExecution.id.in_(list(execution_ids)))
                .all()
            )
        finally:
            session.close()
    except Exception as exc:
        logger.warning(f"[QUEUE] Couldn't read answer models for pacing ({exc}); queuing unpaced")
        return {}
    paced = {}
    for eid, model in rows:
        prefix = current_model(model or "").split(":", 1)[0].strip().upper()
        if prefix in PACED_PROVIDERS:
            paced[eid] = PACED_PROVIDERS[prefix]
    return paced


def _publish_batch(messages: list[dict]) -> None:
    base = _env("QSTASH_URL", "https://qstash.upstash.io").rstrip("/")
    response = httpx.post(
        f"{base}/v2/batch",
        headers={"Authorization": f"Bearer {_env('QSTASH_TOKEN')}", "Content-Type": "application/json"},
        json=messages,
        timeout=20.0,
    )
    response.raise_for_status()


def dispatch(execution_ids: list[int], keys, background_tasks, group: str, lanes: list[list[int]] | None = None) -> str:
    """Starts the given queued answers. Returns the mode used ("qstash" or "inline").

    `group` (e.g. "cycle-12") limits how many of its answers run at once on QStash.
    `lanes` (one id list per engine) is used when PARALLEL_ENGINES is ON
    (services/parallelism.py): engines then run side by side.
    Falls back to inline if QStash can't take them, so a run never silently stalls.
    """
    from app.services import parallelism
    from app.services.runner import run_inline

    if not execution_ids:
        return "inline"
    if mode() == "qstash":
        sealed = seal_credentials(keys)
        if sealed is None:
            logger.warning("[QUEUE] Keys can't be encrypted (ENCRYPTION_SECRET unset); running inline")
        else:
            schedule = parallelism.plan(execution_ids, lanes)
            # OFF: QStash's own setting, as before. ON: one slot per engine lane, capped by PARALLEL_MAX_WORKERS.
            limit = str(schedule.workers) if schedule.parallel else _env("QSTASH_PARALLELISM", "3")
            destination = public_url(ANSWER_TASK_PATH)
            paced = _paced(execution_ids)
            messages = [
                {
                    "destination": destination,
                    "headers": {
                        "Content-Type": "application/json",
                        "Upstash-Retries": "2",
                        "Upstash-Flow-Control-Key": paced.get(eid, (group, ""))[0],
                        "Upstash-Flow-Control-Value": paced.get(eid, ("", f"parallelism={limit}"))[1],
                    },
                    "body": json.dumps({"execution_id": eid, "credentials": sealed}),
                }
                for eid in schedule.order
            ]
            try:
                for i in range(0, len(messages), 100):
                    _publish_batch(messages[i : i + 100])
                logger.info(f"[QUEUE] Queued {len(messages)} answers on QStash ({group})")
                return "qstash"
            except Exception as exc:
                # Answers already published are claimed atomically, so running all inline is safe.
                logger.error(f"[QUEUE] QStash publish failed ({exc}); running {group} inline")
    background_tasks.add_task(run_inline, execution_ids, keys, lanes)
    return "inline"


# ── Verifying calls from QStash ────────────────────────────────────────────────

def _matches_body(claim: str, body: bytes) -> bool:
    digest = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode()
    return claim.rstrip("=") == digest.rstrip("=")


def verify_qstash(signature: str | None, body: bytes, path: str) -> bool:
    """True if `signature` (the Upstash-Signature header) is a valid QStash JWT for this body and path."""
    if not signature:
        return False
    for key in (_env("QSTASH_CURRENT_SIGNING_KEY"), _env("QSTASH_NEXT_SIGNING_KEY")):
        if not key:
            continue
        try:
            claims = jwt.decode(signature, key, algorithms=["HS256"], issuer="Upstash", leeway=10, options={"verify_aud": False})
        except jwt.PyJWTError:
            continue
        sub = str(claims.get("sub", ""))
        if sub.split("?", 1)[0].rstrip("/").endswith(path.rstrip("/")) and _matches_body(str(claims.get("body", "")), body):
            return True
    return False


async def require_internal_caller(request: Request, *, allow_cron_secret: bool) -> bytes:
    """Accepts QStash-signed calls, and for the cron tick also `Authorization: Bearer $CRON_SECRET`
    (Vercel Cron, GitHub Actions, cron-job.org...). Returns the raw body."""
    body = await request.body()
    if verify_qstash(request.headers.get("upstash-signature"), body, request.url.path):
        return body
    secret = _env("CRON_SECRET")
    if allow_cron_secret and secret and len(secret) >= 16:
        import hmac

        if hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {secret}"):
            return body
    raise HTTPException(401, "Not authorised")
