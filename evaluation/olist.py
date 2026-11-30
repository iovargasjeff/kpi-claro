import argparse
import json
import os
from pathlib import Path

from google import genai
from google.genai import types

from app.generation import generate
from app.logistics import DEFAULTS, evidence_for, load_dashboard


def main():
    parser = argparse.ArgumentParser(description="Evalúa la recuperación y generación sobre Olist.")
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    directory = Path(__file__).resolve().parent
    questions = json.loads((directory / "olist-questions.json").read_text(encoding="utf-8"))
    samples = []
    for item in questions:
        filters = {key: item.get(key, value) for key, value in DEFAULTS.items()}
        dashboard = load_dashboard(**filters)
        sources = evidence_for(item["question"], dashboard)
        found = sources[0]["id"] if sources else None
        if found != item["evidence"]:
            parser.exit(1, f"{item['question']}: se esperaba {item['evidence']}, se obtuvo {found}.\n")
        samples.append((item, filters, sources))
    print(f"Olist: {len(samples)}/{len(questions)} consultas recuperaron el resultado esperado o reportaron evidencia insuficiente.")
    if not args.generate:
        return

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        parser.error("Configura GEMINI_API_KEY para probar Gemini real.")
    model = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
    destination = directory / "results.local.json"
    results = []
    with genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30000)) as client:
        for item, filters, sources in samples:
            question = item["question"]
            baseline = generate(client, model, question, filters, [], grounded=False, logistics=True)
            rag = generate(client, model, question, filters, sources, logistics=True) if sources else None
            valid = bool(rag and rag.supported and rag.answer.strip() and 1 in rag.citations
                         and all(1 <= number <= len(sources) for number in rag.citations))
            results.append({**item, "filters": filters, "sin_documentos": baseline.model_dump(),
                            "rag": rag.model_dump() if valid else {"supported": False}, "sources": sources,
                            "revision_humana": {"sin_documentos_correcta": None, "rag_correcta": None, "citas_respaldan_respuesta": None}})
            destination.write_text(json.dumps({"model": model, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Revisa exactitud, abstenciones y citas en {destination}.")


if __name__ == "__main__":
    main()
