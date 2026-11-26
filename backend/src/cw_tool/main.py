"""Application factory. Run with:  uvicorn cw_tool.main:app --reload --app-dir src"""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cw_tool.infrastructure.config import load_env_file
from cw_tool.infrastructure.paths import BACKEND_ENV_FILE
from cw_tool.presentation.api.routes import router

DEFAULT_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def create_app(allowed_origins: Sequence[str] = DEFAULT_ORIGINS) -> FastAPI:
    app = FastAPI(title="Clark-Wilson Modeling Tool", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


load_env_file(BACKEND_ENV_FILE)  # before the first request reads CW_LLM_* settings
app = create_app()
