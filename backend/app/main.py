"""FastAPI entry point."""
from contextlib import asynccontextmanager  # load asynccontextmanager from tools for start and clean-up code

from fastapi import FastAPI  # load FastAPI from FastAPI, the web server library
from fastapi.middleware.cors import CORSMiddleware  # load CORSMiddleware from FastAPI, the web server library

from app.api.v1.router import api_router  # load api_router from our own "router" file
from app.core.config import settings  # load settings from our own "config" file



@asynccontextmanager  # turns the function below into start and stop code
async def lifespan(_: FastAPI):  # what happens when the server starts and stops
    # Start the background answer analysis and load its models while the candidate sets up.
    from app.api.v1.routes.analysis import jobs  # load jobs from our own "analysis" file

    jobs.start(warm_up=settings.warm_up_models)  # start the background worker and load the models
    yield  # the server runs while waiting here


app = FastAPI(title="Interview Eval Agent API", version="0.1.0", lifespan=lifespan)  # create the server application

app.add_middleware(  # add a safety rule about who may call the server
    CORSMiddleware,  # CORS (Cross-Origin Resource Sharing) lets the website call the server
    allow_origins=settings.cors_origins.split(","),  # only these website addresses are allowed
    allow_credentials=True,  # allow cookies
    allow_methods=["*"],  # allow every request type
    allow_headers=["*"],  # allow every request header
)  # end of the app.add_middleware call

app.include_router(api_router, prefix="/api/v1")  # add all version 1 addresses


@app.get("/health")  # address to test if the server is alive
def health() -> dict[str, str]:  # health check
    return {"status": "ok"}  # say that all is fine
