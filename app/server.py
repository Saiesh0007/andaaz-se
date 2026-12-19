"""FastAPI server: serves the page, runs the agent as a background job, stores recipes as JSON."""

import json
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent

ROOT = Path(__file__).resolve().parent.parent
RECIPES = ROOT / "recipes"
SAMPLES = ROOT / "samples"
STATIC = ROOT / "static"
RECIPES.mkdir(exist_ok=True)

@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(title="Andaaz Se", lifespan=lifespan)
JOBS: dict[str, dict] = {}
RUN_LOCK = threading.Lock()  # one local model, one job at a time
WARM = {"state": "cold"}


class NewRecipe(BaseModel):
    transcript: str = Field(min_length=20, max_length=8000)
    cook: str = Field(default="Dadi", max_length=40)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "recipe"


def _work(job_id: str) -> None:
    job = JOBS[job_id]
    with RUN_LOCK:
        job["status"], job["started"] = "running", time.time()
        try:
            draft = agent.run(job["transcript"], job["draft"])
            recipe_id = f"{_slug(draft['title'])}-{job_id[:6]}"
            recipe = {
                "id": recipe_id,
                "title": draft["title"],
                "cook": job["cook"],
                "created": datetime.now().isoformat(timespec="seconds"),
                "model": agent.MODEL_ID,
                "seconds": round(time.time() - job["started"]),
                "ingredients": draft["ingredients"],
                "steps": draft["steps"],
                "cues": draft["cues"],
                "trace": draft["trace"],
                "transcript": job["transcript"],
            }
            (RECIPES / f"{recipe_id}.json").write_text(json.dumps(recipe, ensure_ascii=False, indent=2), "utf-8")
            job.update(status="done", recipe=recipe)
        except Exception as exc:  # surface model/connection errors to the page
            job.update(status="error", error=f"{type(exc).__name__}: {exc}")


@app.post("/api/jobs")
def create_job(body: NewRecipe):
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "queued", "transcript": body.transcript, "cook": body.cook.strip() or "Dadi",
                    "draft": {"title": "", "ingredients": [], "steps": [], "cues": [], "trace": []},
                    "created": time.time()}
    threading.Thread(target=_work, args=(job_id,), daemon=True).start()
    return {"id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "No such job")
    started = job.get("started")
    return {"status": job["status"], "trace": job["draft"]["trace"], "recipe": job.get("recipe"),
            "error": job.get("error"), "elapsed": round(time.time() - started) if started else 0}


@app.get("/api/recipes")
def list_recipes():
    out = []
    for f in sorted(RECIPES.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        r = json.loads(f.read_text("utf-8"))
        out.append({"id": r["id"], "title": r["title"], "cook": r.get("cook", "Dadi"), "created": r["created"]})
    return out


@app.get("/api/recipes/{recipe_id}")
def get_recipe(recipe_id: str):
    path = RECIPES / f"{_slug(recipe_id)}.json"
    if not path.exists():
        raise HTTPException(404, "No such recipe")
    return json.loads(path.read_text("utf-8"))


@app.delete("/api/recipes/{recipe_id}")
def delete_recipe(recipe_id: str):
    path = RECIPES / f"{_slug(recipe_id)}.json"
    if path.exists():
        path.unlink()
    return {"ok": True}


@app.get("/api/samples")
def list_samples():
    return [{"name": f.stem, "title": f.stem.replace("_", " ").title(), "text": f.read_text("utf-8")}
            for f in sorted(SAMPLES.glob("*.txt"))]


@app.get("/api/health")
def health():
    try:
        tags = httpx.get(f"{agent.OLLAMA_HOST}/api/tags", timeout=3).json()
        names = [m["name"] for m in tags.get("models", [])]
        has_model = any(n == agent.MODEL_ID or n.startswith(agent.MODEL_ID + ":") for n in names)
        return {"ollama": True, "model": agent.MODEL_ID, "model_ready": has_model, "warm": WARM["state"]}
    except Exception:
        return {"ollama": False, "model": agent.MODEL_ID, "model_ready": False, "warm": WARM["state"]}


def _warm_up() -> None:
    """Load the model and cache the system prompt + tool schemas so the first real run is faster."""
    with RUN_LOCK:
        WARM["state"] = "warming"
        try:
            agent.warm_up()
            WARM["state"] = "warm"
        except Exception:
            WARM["state"] = "cold"



@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
