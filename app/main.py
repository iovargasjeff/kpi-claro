import os
from collections import deque
from pathlib import Path
from threading import Lock
from time import monotonic

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from google import genai
from google.genai import errors, types
from httpx import RequestError
from pydantic import BaseModel, Field, ValidationError

from app.generation import generate
from app.logistics import DEFAULTS, evidence_for, load_dashboard
from app.reconciliation import load_case
from app.retrieval import Corpus


corpus = Corpus()
case = load_case()
app = FastAPI(title="KPI Claro")
NO_EVIDENCE = "Los documentos disponibles no contienen evidencia suficiente para responder."
generation_events = deque()
generation_lock = Lock()
MAX_PER_DAY = 120
MAX_PER_MINUTE = 8


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class LogisticsQuestion(Question):
    baseline: str = DEFAULTS["baseline"]
    current: str = DEFAULTS["current"]
    state: str = DEFAULTS["state"]


def reserve_generation():
    now = monotonic()
    with generation_lock:
        while generation_events and now - generation_events[0] >= 86400:
            generation_events.popleft()
        if len(generation_events) >= MAX_PER_DAY or sum(now - event < 60 for event in generation_events) >= MAX_PER_MINUTE:
            raise HTTPException(429, "Se alcanzó el límite de la demo. Intenta más tarde.")
        generation_events.append(now)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).with_name("logistics.html"))


@app.get("/caso-original", include_in_schema=False)
def original_case():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "revision": os.getenv("APP_REVISION", "local")}


@app.get("/api/case")
def get_case():
    source_ids = dict.fromkeys(source for order in case["pedidos"] for source in order["fuentes"])
    return {**case, "fuentes": corpus.sources(source_ids)}


@app.get("/api/logistics")
def logistics_dashboard(baseline: str = DEFAULTS["baseline"], current: str = DEFAULTS["current"], state: str = DEFAULTS["state"]):
    try:
        return load_dashboard(baseline, current, state)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/logistics/ask")
def ask_logistics(payload: LogisticsQuestion):
    question = payload.question.strip()
    if not question:
        raise HTTPException(422, "Escribe una pregunta.")
    dashboard = logistics_dashboard(payload.baseline, payload.current, payload.state)
    sources = evidence_for(question, dashboard)
    if not sources:
        return {"answer": NO_EVIDENCE, "sources": [], "mode": "insufficient"}
    if not os.getenv("GEMINI_API_KEY"):
        return {"answer": sources[0]["text"], "sources": sources, "mode": "calculated"}
    selection = {"mes_base": payload.baseline, "mes_de_análisis": payload.current, "destino": dashboard["state_name"]}
    reply = answer_from_model(question, selection, sources, logistics=True)
    return {**reply, "mode": "rag" if reply["sources"] else "insufficient"}


@app.post("/api/ask")
def ask(payload: Question):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Escribe una pregunta.")

    candidate_sources = corpus.for_question(question, case["pedidos"])
    if not candidate_sources:
        return {"answer": NO_EVIDENCE, "sources": []}

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return {"answer": "La generación requiere una clave de Gemini. Puedes consultar los extractos recuperados.", "sources": candidate_sources}

    return answer_from_model(question, case, candidate_sources)


def answer_from_model(question, context, candidate_sources, *, logistics=False):
    model = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"

    reserve_generation()
    try:
        with genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=18000)) as client:
            answer = generate(client, model, question, context, candidate_sources, logistics=logistics)
    except errors.APIError as error:
        if error.code == 429:
            raise HTTPException(429, "Se agotó temporalmente la cuota del generador. Intenta más tarde.") from error
        raise HTTPException(503, "El generador no está disponible. Intenta de nuevo.") from error
    except (RequestError, OSError, ValidationError) as error:
        raise HTTPException(status_code=503, detail="El generador no está disponible. Intenta de nuevo.") from error

    if not answer.supported or not answer.answer.strip() or not answer.citations:
        return {"answer": NO_EVIDENCE, "sources": []}
    if any(index < 1 or index > len(candidate_sources) for index in answer.citations) or (logistics and 1 not in answer.citations):
        return {"answer": NO_EVIDENCE, "sources": []}
    return {"answer": answer.answer, "sources": [candidate_sources[index - 1] for index in dict.fromkeys(answer.citations)]}
