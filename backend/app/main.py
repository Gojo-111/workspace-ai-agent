from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.agent import router as agent_router
from app.api.v1.auth import router as auth_router
from app.api.v1.integrations import router as integrations_router
from app.config.settings import settings
from app.middleware.csrf import CSRFMiddleware
from app.middleware.rate_limit import RateLimitMiddleware, RateLimiter
from app.services.cleanup import lifespan


app = FastAPI(
    title="Workspace AI Agent",
    lifespan=lifespan,
)


app.add_middleware(CSRFMiddleware)

rate_limiter = RateLimiter(
    default_limit=60,
    default_window_seconds=60,
)

# One run can mean many LLM and Google calls
rate_limiter.add_rule(
    "/api/v1/agent/runs",
    limit=10,
    window_seconds=60,
)


app.add_middleware(
    RateLimitMiddleware,
    limiter=rate_limiter,
)


# Added last so that it runs first: errors from the middleware above need the CORS
# headers too, or the extension can't read them.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_allowed_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(
    auth_router,
    prefix="/api/v1",
)

app.include_router(
    integrations_router,
    prefix="/api/v1",
)


app.include_router(
    agent_router,
    prefix="/api/v1",
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    return {"status": "ready"}
