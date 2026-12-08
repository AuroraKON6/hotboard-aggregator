"""FastAPI 应用入口。

启动（在 backend/ 目录下）：
    uvicorn app.main:app --reload --port 8001
"""
from __future__ import annotations

from fastapi import FastAPI

from . import __version__
from .api.routes import adp, analyses, health, hot_items, sources, stories

app = FastAPI(
    title="事件脉络 API",
    version=__version__,
    description="热点事件的背景、导火索、发展、回应、结果与后续影响时间线服务。",
)

app.include_router(health.router, prefix="/api")
app.include_router(hot_items.router, prefix="/api")
app.include_router(analyses.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(stories.router, prefix="/api")
app.include_router(adp.router, prefix="/api")


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"name": "event-context-timeline", "version": __version__, "docs": "/docs"}
