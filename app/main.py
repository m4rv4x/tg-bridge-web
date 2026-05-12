"""Application FastAPI — interface web tg-bridge."""

import hashlib
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, Form, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy import select, desc

from .config import settings
from .database import init_db, async_session
from .models import Rule, ForwardLog
from .telegram_service import tg_service
from .daemon import Daemon

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

templates = Jinja2Templates(directory="app/templates")


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def _auth_token() -> str:
    if not settings.admin_password:
        return ""
    return hashlib.sha256(settings.admin_password.encode()).hexdigest()[:32]


def require_auth(request: Request):
    if not settings.admin_password:
        return
    token = request.cookies.get("tgb_auth")
    if token != _auth_token():
        raise HTTPException(status_code=401, detail="Unauthorized")


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    async def _on_auth():
        """Démarre le daemon dès que le QR est scanné."""
        if app.state.daemon is None and await tg_service.is_authorized():
            app.state.daemon = Daemon(tg_service.client)
            await app.state.daemon.start()
            log.info("Daemon started after QR auth.")

    tg_service.on_authorized = _on_auth

    if await tg_service.is_authorized():
        app.state.daemon = Daemon(tg_service.client)
        await app.state.daemon.start()
        log.info("Daemon auto-started (already authorized).")
    else:
        app.state.daemon = None

    yield

    if app.state.daemon:
        await app.state.daemon.stop()
    await tg_service.disconnect()


app = FastAPI(title="TG Bridge", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    try:
        require_auth(request)
    except HTTPException:
        return templates.TemplateResponse("login.html", {"request": request})
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if not settings.admin_password:
        return RedirectResponse("/")
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
async def login_post(password: str = Form(...)):
    if not settings.admin_password:
        return RedirectResponse("/", status_code=302)
    if password == settings.admin_password:
        resp = RedirectResponse("/", status_code=302)
        resp.set_cookie("tgb_auth", _auth_token(), httponly=True)
        return resp
    return RedirectResponse("/login?error=1", status_code=302)


# ---------------------------------------------------------------------------
# API — Status & QR
# ---------------------------------------------------------------------------

@app.get("/api/status")
async def api_status(_=Depends(require_auth)):
    return {"authorized": await tg_service.is_authorized()}


@app.get("/api/qr")
async def api_qr(_=Depends(require_auth)):
    if await tg_service.is_authorized():
        # Démarre le daemon s'il ne tourne pas encore
        if app.state.daemon is None:
            app.state.daemon = Daemon(tg_service.client)
            await app.state.daemon.start()
        return {"authorized": True}
    qr = await tg_service.get_qr()
    return {"authorized": False, "qr": qr}


# ---------------------------------------------------------------------------
# API — Dialogs
# ---------------------------------------------------------------------------

@app.get("/api/dialogs")
async def api_dialogs(_=Depends(require_auth)):
    return await tg_service.get_dialogs()


# ---------------------------------------------------------------------------
# API — Rules
# ---------------------------------------------------------------------------

class RuleIn(BaseModel):
    name: str
    source_id: int
    dest_id: int
    header: str = ""
    all_keywords: list[str] = []
    any_keywords: list[str] = []
    exclude_keywords: list[str] = []
    min_length: int = 0
    max_length: int = 0
    regex: str = ""


@app.get("/api/rules")
async def api_rules(_=Depends(require_auth)):
    async with async_session() as db:
        result = await db.execute(select(Rule).order_by(Rule.created_at.desc()))
        rules = result.scalars().all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "source_id": r.source_id,
                "dest_id": r.dest_id,
                "enabled": r.enabled,
                "header": r.header,
                "all_keywords": r.all_keywords,
                "any_keywords": r.any_keywords,
                "exclude_keywords": r.exclude_keywords,
                "min_length": r.min_length,
                "max_length": r.max_length,
                "regex": r.regex,
            }
            for r in rules
        ]


@app.post("/api/rules")
async def api_create_rule(data: RuleIn, _=Depends(require_auth)):
    async with async_session() as db:
        rule = Rule(**data.model_dump())
        db.add(rule)
        await db.commit()
        await db.refresh(rule)

    if app.state.daemon:
        await app.state.daemon.reload()
    return {"ok": True, "id": rule.id}


@app.delete("/api/rules/{rule_id}")
async def api_delete_rule(rule_id: int, _=Depends(require_auth)):
    async with async_session() as db:
        rule = await db.get(Rule, rule_id)
        if not rule:
            raise HTTPException(404, "Rule not found")
        await db.delete(rule)
        await db.commit()

    if app.state.daemon:
        await app.state.daemon.reload()
    return {"ok": True}


@app.post("/api/rules/{rule_id}/toggle")
async def api_toggle_rule(rule_id: int, _=Depends(require_auth)):
    async with async_session() as db:
        rule = await db.get(Rule, rule_id)
        if not rule:
            raise HTTPException(404, "Rule not found")
        rule.enabled = not rule.enabled
        await db.commit()

    if app.state.daemon:
        await app.state.daemon.reload()
    return {"ok": True, "enabled": rule.enabled}


# ---------------------------------------------------------------------------
# API — Send test
# ---------------------------------------------------------------------------

@app.post("/api/send-test")
async def api_send_test(chat_id: int = Form(...), message: str = Form(...), _=Depends(require_auth)):
    ok = await tg_service.send_message(chat_id, message)
    return {"ok": ok}


# ---------------------------------------------------------------------------
# API — Logs
# ---------------------------------------------------------------------------

@app.get("/api/logs")
async def api_logs(limit: int = 50, _=Depends(require_auth)):
    async with async_session() as db:
        result = await db.execute(
            select(ForwardLog).order_by(desc(ForwardLog.created_at)).limit(limit)
        )
        logs = result.scalars().all()
        return [
            {
                "id": l.id,
                "rule_name": l.rule_name,
                "source_id": l.source_id,
                "dest_id": l.dest_id,
                "preview": l.preview,
                "status": l.status,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
