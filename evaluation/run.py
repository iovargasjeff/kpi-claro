import argparse
import json
import os
from pathlib import Path

from google import genai
from google.genai import types

from app.generation import generate
from app.reconciliation import load_case
from app.retrieval import Corpus


DIRECTORY = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Evalúa la recuperación y compara respuestas de Gemini.")
    parser.add_argument("--generate", action="store_true", help="Ejecuta la comparación con Gemini real.")
    args = parser.parse_args()
    questions = json.loads((DIRECTORY / "questions.json").read_text(encoding="utf-8"))
    case = load_case()
    corpus = Corpus()
    retrieved = [(item, corpus.for_question(item["question"], case["pedidos"])) for item in questions]
    expected_count = sum(item["source"] is not None for item in questions)
    absent_count = len(questions) - expected_count
    hits = sum(item["source"] in {source["id"] for source in sources} for item, sources in retrieved)
    abstentions = sum(item["source"] is None and not sources for item, sources in retrieved)
    for item, sources in retrieved:
        print(f"{item['id']}: {', '.join(source['id'] for source in sources) or 'sin candidatos'}")
    print(f"Fuente esperada entre los tres resultados: {hits}/{expected_count}")
    print(f"Sin candidatos en consultas fuera del corpus: {abstentions}/{absent_count}")
    if hits < 8 or abstentions < 2:
        parser.exit(1, "La recuperación no supera la referencia mínima.\n")

    if not args.generate:
        return
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        parser.error("Configura GEMINI_API_KEY para comparar las respuestas.")
    model = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
    records = []
    result_path = DIRECTORY / "results.local.json"
    with genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30000)) as client:
        for item, sources in retrieved:
            baseline = generate(client, model, item["question"], case, [], grounded=False)
            rag = generate(client, model, item["question"], case, sources) if sources else None
            citation_ids = [sources[index - 1]["id"] for index in rag.citations if 1 <= index <= len(sources)] if rag else []
            rag_supported = bool(rag and rag.supported and rag.answer.strip() and citation_ids and len(citation_ids) == len(rag.citations))
            records.append({
                **item, "sin_documentos": baseline.model_dump(),
                "rag": {"answer": rag.answer if rag_supported else None, "supported": rag_supported, "fuentes": citation_ids},
                "revision_humana": {"sin_documentos_correcta": None, "rag_correcta": None, "citas_respaldan_respuesta": None},
            })
            result_path.write_text(json.dumps({"model": model, "results": records}, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Generadas ambas variantes para {item['id']}")
    print(f"Abstenciones sin documentos: {sum(not row['sin_documentos']['supported'] for row in records)}/{len(records)}")
    print(f"Abstenciones RAG: {sum(not row['rag']['supported'] for row in records)}/{len(records)}")
    print(f"Revisa exactitud y citas en {result_path.name}.")


if __name__ == "__main__":
    main()
