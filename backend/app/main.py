"""FastAPI entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings



@asynccontextmanager
async def lifespan(_: FastAPI):
    # Start the background answer analysis and load its models while the candidate sets up.
    from app.api.v1.routes.analysis import jobs

    jobs.start(warm_up=settings.warm_up_models)
    yield


app = FastAPI(title="Interview Eval Agent API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
