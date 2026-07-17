from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from contextlib import asynccontextmanager
import logging
import os

from .models import AskRequest, AskResponse
from .config import settings
from .cli import seed
from .agent import generate_answer
from .vectorstore import get_vectorstore

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Try to ensure a local db connection or any async setup if needed
    yield

app = FastAPI(title="Policy & Compliance Copilot", lifespan=lifespan)

# Setup static files directory
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if not os.path.exists(STATIC_DIR):
    os.makedirs(STATIC_DIR)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return "<h1>Copilot API Running</h1><p>Please add static/index.html for UI.</p>"

@app.post("/api/admin/seed")
def api_seed():
    """Triggers the document ingestion and seeding process."""
    try:
        seed()
        return {"status": "success", "message": "Corpus seeded and ingested."}
    except Exception as e:
        logger.error(f"Seed error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/admin/status")
def api_status():
    """Returns the current configuration and status."""
    return {
        "vector_backend": settings.vector_backend,
        "pii_provider": settings.pii_provider,
        "environment": settings.app_env,
        "gemini_model": settings.gemini_model,
        "use_vertex": settings.google_genai_use_vertexai
    }

@app.post("/api/ask", response_model=AskResponse)
def ask_question(request: AskRequest):
    """Answers a question based on user groups."""
    try:
        vs = get_vectorstore()
        logger.info(f"Searching for groups: {request.user_groups}")
        chunks = vs.search(query=request.question, user_groups=request.user_groups, limit=3)
        response = generate_answer(request.question, chunks)
        return response
    except Exception as e:
        logger.error(f"Ask error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
