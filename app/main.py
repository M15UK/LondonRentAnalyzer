"""FastAPI application: the API, authentication and the web pages.

Start it with:  uvicorn app.main:create_app --factory

Request flow for an analysis:
  web page -> POST /api/analyses (token checked, input validated)
           -> PriceModel builds features and predicts (AI model)
           -> pricing rules turn the prediction into a verdict (business rules)
           -> result saved to SQLite and returned -> results page
"""
import logging
import secrets
import sqlite3
import sys
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent / "src"))

from app.config import load_settings  # noqa: E402
from app.database import Database  # noqa: E402
from app.model_service import PriceModel, UnknownOption  # noqa: E402
from app.schemas import Credentials, ListingRequest, Token  # noqa: E402
from app.security import (  # noqa: E402
    LoginLimiter,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)

log = logging.getLogger("rent_analyzer")
STATIC = APP_DIR / "static"
PAGES = {"/login": "login.html", "/analyse": "analyse.html", "/result": "result.html"}
# Only our own pages get this policy; FastAPI's /docs page loads its own scripts from a CDN
PAGE_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
    "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
    "img-src 'self' data: https:; "
    "connect-src 'self' https://api.postcodes.io; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)


def create_app(settings=None, model=None):
    settings = settings or load_settings()
    db = Database(settings.database_path)
    model = model or PriceModel(settings.model_dir)
    limiter = LoginLimiter(settings.max_login_failures, settings.lockout_seconds)
    dummy_login = hash_password(secrets.token_hex(16))
    bearer = HTTPBearer(auto_error=False)

    app = FastAPI(title="London Rental Market Analyzer", version=model.card["version"])
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def check_for_updates(request, call_next):
        response = await call_next(request)
        path = request.url.path
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not path.startswith("/api/"):
            # Without this, browsers reuse old copies of pages and styles for hours after an update
            response.headers["Cache-Control"] = "no-cache"
        if path in PAGES:
            response.headers["Content-Security-Policy"] = PAGE_SECURITY_POLICY
        return response

    def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
        payload = decode_token(credentials.credentials, settings.secret_key) if credentials else None
        # A valid token is not enough: the account may be gone, for example after the database was reset
        account = db.find_user(payload["name"]) if payload else None
        if account is None or account["id"] != int(payload["sub"]):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in again",
                                headers={"WWW-Authenticate": "Bearer"})
        return {"id": int(payload["sub"]), "username": payload["name"]}

    # Web pages
    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/login")

    for path, filename in PAGES.items():
        app.add_api_route(path, lambda f=filename: FileResponse(STATIC / f),
                          methods=["GET"], include_in_schema=False)

    # Authentication
    @app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
    def register(body: Credentials):
        if db.find_user(body.username):
            raise HTTPException(status.HTTP_409_CONFLICT, "That username is already taken")
        password_hash, salt = hash_password(body.password)
        try:
            db.create_user(body.username, password_hash, salt)
        except sqlite3.IntegrityError:
            raise HTTPException(status.HTTP_409_CONFLICT, "That username is already taken")
        return {"username": body.username}

    @app.post("/api/auth/login", response_model=Token)
    def login(body: Credentials, request: Request):
        # Count failures per device and username, so a stranger cannot lock the real owner out
        device = request.client.host if request.client else "unknown"
        attempt_key = f"{device}|{body.username.lower()}"
        if limiter.is_blocked(attempt_key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                "Too many failed attempts. Try again in 15 minutes.")
        user = db.find_user(body.username)
        # Always check a hash, so unknown usernames are not answered noticeably faster
        stored = (user["password_hash"], user["salt"]) if user else dummy_login
        if not verify_password(body.password, *stored) or user is None:
            limiter.record_failure(attempt_key)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
        limiter.reset(attempt_key)
        token = create_token(user["id"], user["username"], settings.secret_key,
                             settings.token_minutes)
        return Token(access_token=token, expires_in_minutes=settings.token_minutes)

    # Model and business rules
    @app.get("/api/options")
    def options():
        return model.options()

    @app.post("/api/analyses", status_code=status.HTTP_201_CREATED)
    def create_analysis(body: ListingRequest, user=Depends(current_user)):
        listing = body.model_dump()
        try:
            verdict = model.analyse(listing)
        except UnknownOption as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
        analysis_id = db.save_analysis(user["id"], listing, verdict, model.version)
        log.info("analysis %s for user %s: %s", analysis_id, user["id"], verdict.verdict)
        return db.get_analysis(analysis_id, user["id"])

    @app.get("/api/analyses")
    def list_analyses(user=Depends(current_user)):
        return db.list_analyses(user["id"])

    @app.get("/api/analyses/{analysis_id}")
    def get_analysis(analysis_id: int, user=Depends(current_user)):
        analysis = db.get_analysis(analysis_id, user["id"])
        if analysis is None:
            # Same answer whether it does not exist or belongs to someone else
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
        return analysis

    @app.get("/api/market/{borough}")
    def market(borough: str, user=Depends(current_user)):
        try:
            current = model.market(borough)
        except UnknownOption as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error))
        return {**current, "history": db.borough_history(borough)}

    @app.get("/api/health")
    def health():
        return {"status": "ok", "model": model.version}

    return app
