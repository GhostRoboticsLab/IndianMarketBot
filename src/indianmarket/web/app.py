"""FastAPI app — REST endpoints + WebSocket /live.

Mounted into the asyncio loop alongside the APScheduler daemon by
`indianmarket.cli.commands.serve`. Reads are pure DuckDB (no yfinance);
the daemon is the only writer.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import (
    Depends, FastAPI, HTTPException, Query, Request,
    WebSocket, WebSocketDisconnect,
)
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import snapshot
from .auth import require_auth, require_auth_ws_token


log = logging.getLogger("indianmarket.web")
TEMPLATE_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


# ---------------------------------------------------------------------------
# App + lifespan
# ---------------------------------------------------------------------------

class _PushHub:
    """Fan-out for /live WebSocket clients.

    Each connected socket gets the same JSON snapshot every tick. Slow / dead
    clients are removed on first send-failure so they don't block fast ones.
    """

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._task: asyncio.Task | None = None

    async def add(self, ws: WebSocket) -> None:
        self._clients.add(ws)

    def remove(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def broadcast_loop(self, interval_sec: float = 2.0) -> None:
        """Background task: poll snapshot, push to all clients."""
        while True:
            try:
                if self._clients:
                    payload = snapshot.full_snapshot(
                        equity_limit=90, signals_limit=15, events_limit=20,
                    )
                    msg = json.dumps(payload, default=str)
                    dead = []
                    for ws in list(self._clients):
                        try:
                            await ws.send_text(msg)
                        except Exception:
                            dead.append(ws)
                    for ws in dead:
                        self.remove(ws)
            except Exception as e:
                log.warning("push hub iteration failed: %s", e)
            await asyncio.sleep(interval_sec)


_hub = _PushHub()


@contextlib.asynccontextmanager
async def _lifespan(app: FastAPI):
    """Start the push loop with the app; cancel on shutdown."""
    _hub._task = asyncio.create_task(_hub.broadcast_loop())
    log.info("web app started — WebSocket push hub running")
    try:
        yield
    finally:
        if _hub._task:
            _hub._task.cancel()
            with contextlib.suppress(BaseException):
                await _hub._task
        log.info("web app stopped")


def build_app() -> FastAPI:
    app = FastAPI(
        title="IndianMarketBot",
        description="Live REST + WebSocket service for the imbot dashboard.",
        version="0.1.0",
        lifespan=_lifespan,
    )

    # Build a Jinja2 Environment with cache disabled — works around a Python
    # 3.14 quirk where the cache key (a tuple containing the globals dict) is
    # unhashable. Starlette doesn't expose cache_size on Jinja2Templates so we
    # construct the env ourselves.
    import jinja2
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=jinja2.select_autoescape(["html", "xml"]),
        cache_size=0,
    )
    templates = Jinja2Templates(env=env)
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # -------- REST endpoints (all read-only) --------

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "ts": datetime.utcnow().isoformat()}

    @app.get("/api/account", dependencies=[Depends(require_auth)])
    async def account():
        return snapshot.account_json()

    @app.get("/api/positions", dependencies=[Depends(require_auth)])
    async def positions():
        return snapshot.positions_json()

    @app.get("/api/signals", dependencies=[Depends(require_auth)])
    async def signals(limit: int = Query(20, ge=1, le=200)):
        return snapshot.signals_json(limit=limit)

    @app.get("/api/events", dependencies=[Depends(require_auth)])
    async def events(limit: int = Query(30, ge=1, le=500)):
        return snapshot.events_json(limit=limit)

    @app.get("/api/equity", dependencies=[Depends(require_auth)])
    async def equity(limit: int = Query(90, ge=1, le=1000)):
        return snapshot.equity_json(limit=limit)

    @app.get("/api/drawdown", dependencies=[Depends(require_auth)])
    async def drawdown(limit: int = Query(90, ge=1, le=1000)):
        return snapshot.drawdown_json(limit=limit)

    @app.get("/api/trades", dependencies=[Depends(require_auth)])
    async def trades(limit: int = Query(50, ge=1, le=500)):
        return snapshot.trades_json(limit=limit)

    @app.get("/api/allocation", dependencies=[Depends(require_auth)])
    async def allocation():
        return snapshot.allocation_json()

    @app.get("/api/quotes", dependencies=[Depends(require_auth)])
    async def quotes():
        return snapshot.quotes_json()

    @app.get("/api/regime", dependencies=[Depends(require_auth)])
    async def regime():
        return snapshot.regime_json()

    @app.get("/api/snapshot", dependencies=[Depends(require_auth)])
    async def full_snapshot_endpoint():
        return snapshot.full_snapshot()

    # -------- WebSocket --------

    @app.websocket("/live")
    async def live(ws: WebSocket, token: str | None = Query(default=None)):
        if not require_auth_ws_token(token):
            await ws.close(code=1008, reason="unauthorized")
            return
        await ws.accept()
        await _hub.add(ws)
        log.info("ws connected: %s clients", _hub.client_count)
        # Send an initial snapshot immediately so the client doesn't wait.
        try:
            initial = snapshot.full_snapshot()
            await ws.send_text(json.dumps(initial, default=str))
        except Exception:
            _hub.remove(ws)
            return
        try:
            while True:
                # Keep the socket alive; client may send pings or ignored msgs.
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        except Exception as e:
            log.debug("ws closed: %s", e)
        finally:
            _hub.remove(ws)
            log.info("ws disconnected: %s clients", _hub.client_count)

    # -------- Dashboard HTML (filled in P5) --------

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        # New Starlette signature: (request, name, context, ...)
        return templates.TemplateResponse(
            request, "index.html", {"title": "IndianMarketBot"},
        )

    return app
