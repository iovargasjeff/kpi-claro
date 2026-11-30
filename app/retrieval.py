import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


CORPUS = Path(__file__).resolve().parents[1] / "docs" / "kpis"
STOP_WORDS = "a al con cual cuando de del el en es la las lo los o para por que se si su un una y".split()


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    text: str
    path: str


class Corpus:
    def __init__(self, directory=CORPUS):
        self.sections = []
        for document in sorted(directory.glob("*.md")):
            parts = re.split(r"^## (.+)$", document.read_text(encoding="utf-8"), flags=re.MULTILINE)
            for title, content in zip(parts[1::2], parts[2::2], strict=True):
                anchor = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                self.sections.append(Section(
                    f"{document.stem}#{anchor}", title, content.strip(), f"docs/{directory.name}/{document.name}#{anchor}"
                ))
        self.by_id = {section.id: section for section in self.sections}
        self.vectorizer = TfidfVectorizer(strip_accents="unicode", stop_words=STOP_WORDS, ngram_range=(1, 2))
        self.matrix = self.vectorizer.fit_transform(f"{item.title}\n{item.text}" for item in self.sections)

    def search(self, question, limit=3, minimum_score=0.12):
        vector = self.vectorizer.transform([question])
        scores = cosine_similarity(vector, self.matrix)[0]
        ranked = sorted(zip(self.sections, scores, strict=True), key=lambda match: match[1], reverse=True)
        return [section for section, score in ranked[:limit] if score >= minimum_score]

    def sources(self, ids):
        base = os.getenv("SOURCE_BASE_URL", "").rstrip("/")
        sources = []
        for section_id in ids:
            source = asdict(self.by_id[section_id])
            if base.startswith("https://github.com/"):
                source["url"] = f"{base}/{quote(source['path'], safe='/#')}"
            sources.append(source)
        return sources

    def for_question(self, question, orders):
        mentioned = set(re.findall(r"\bP-\d+\b", question.upper()))
        if mentioned - {order["id"] for order in orders}:
            return []
        order_sources = [source for order in orders if order["id"] in mentioned for source in order["fuentes"]]
        ids = dict.fromkeys([*order_sources, *(section.id for section in self.search(question))])
        return self.sources(list(ids)[:3])
