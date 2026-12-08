"""
Endpoints called by machines, not people: the task queue (one call per answer)
and the scheduler tick. Both reject anything not signed by QStash; the tick also
accepts `Authorization: Bearer $CRON_SECRET` for other cron services.
"""
import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.core import queue
from app.db import SessionLocal
from app.services import runner, scheduler

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


@router.post("/tasks/answer")
async def answer_task(request: Request):
    body = await queue.require_internal_caller(request, allow_cron_secret=False)
    try:
        data = json.loads(body)
        execution_id = int(data["execution_id"])
    except (ValueError, KeyError, TypeError):
        # 4xx tells QStash not to retry a message that can never work.
        raise HTTPException(400, "Bad task")
    credentials = queue.open_credentials(data.get("credentials"))
    status = await run_in_threadpool(runner.run_answer, execution_id, credentials)
    return {"execution_id": execution_id, "status": status}


def _tick(background_tasks: BackgroundTasks) -> dict:
    db = SessionLocal()
    try:
        return scheduler.tick(db, background_tasks)
    finally:
        db.close()


@router.api_route("/cron/tick", methods=["GET", "POST"])
async def cron_tick(request: Request, background_tasks: BackgroundTasks):
    await queue.require_internal_caller(request, allow_cron_secret=True)
    return await run_in_threadpool(_tick, background_tasks)
