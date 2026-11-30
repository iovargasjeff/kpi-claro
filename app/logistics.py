from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from unicodedata import normalize

from app.retrieval import Corpus


ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "olist-monthly.json").read_text(encoding="utf-8"))
METHODS = Corpus(ROOT / "docs" / "logistica")
DEFAULTS = {"baseline": "2018-02", "current": "2018-03", "state": "BR"}
STATE_NAMES = {
    "BR": "Brasil", "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
    "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco",
    "PI": "Piauí", "RJ": "Río de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe",
    "TO": "Tocantins", "ND": "Sin estado registrado",
}
DESTINATIONS = sorted({row[1] for row in DATA["facts"]} - {"BR"}, key=STATE_NAMES.__getitem__)
STATE_OPTIONS = [{"code": code, "name": STATE_NAMES[code]} for code in ["BR", *DESTINATIONS]]


def load_dashboard(baseline, current, state):
    if baseline not in DATA["months"] or current not in DATA["months"] or baseline >= current:
        raise ValueError("Selecciona un mes base anterior al mes de análisis.")
    if state not in {"BR", *DESTINATIONS}:
        raise ValueError("Selecciona un estado disponible.")

    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("""CREATE TABLE facts (
            month TEXT, state TEXT, late INTEGER, orders INTEGER, reviews INTEGER,
            low_reviews INTEGER, phase_n INTEGER, preparation REAL, transit REAL,
            PRIMARY KEY (month, state, late)
        )""")
        connection.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?)", DATA["facts"])
        timeline = [dict(row) for row in connection.execute("""
            SELECT month, SUM(orders) AS orders, SUM(orders * late) AS late,
                   100.0 * SUM(orders * late) / SUM(orders) AS rate
            FROM facts WHERE state = ? GROUP BY month ORDER BY month
        """, (state,))]
        destinations = [dict(row) for row in connection.execute("""
            SELECT state,
                SUM(CASE WHEN month = :baseline THEN late * orders ELSE 0 END) AS before_late,
                SUM(CASE WHEN month = :current THEN late * orders ELSE 0 END) AS after_late,
                SUM(CASE WHEN month = :current THEN orders ELSE 0 END) AS after_orders,
                SUM(CASE WHEN month = :current THEN late * orders ELSE -late * orders END) AS delta
            FROM facts WHERE state != 'BR' AND month IN (:baseline, :current)
            GROUP BY state ORDER BY delta DESC, state
        """, {"baseline": baseline, "current": current})]
        groups = [dict(row) for row in connection.execute("""
            SELECT late, reviews, low_reviews, 100.0 * low_reviews / NULLIF(reviews, 0) AS low_rate,
                   phase_n, preparation, transit
            FROM facts WHERE month = ? AND state = ? ORDER BY late
        """, (current, state))]

    for destination in destinations:
        destination["name"] = STATE_NAMES[destination["state"]]
        orders = destination["after_orders"]
        destination["rate"] = 100 * destination["after_late"] / orders if orders else None
    by_month = {row["month"]: row for row in timeline}
    return {
        "baseline": by_month.get(baseline, {"month": baseline, "orders": 0, "late": 0, "rate": None}),
        "current": by_month.get(current, {"month": current, "orders": 0, "late": 0, "rate": None}),
        "state": state, "state_name": STATE_NAMES[state], "states": STATE_OPTIONS, "months": DATA["months"],
        "timeline": timeline, "destinations": destinations, "groups": groups,
        "source": DATA["source"], "license": DATA["license"],
    }


def evidence_for(question, dashboard):
    words = set(re.findall(r"[a-z0-9]+", normalize("NFKD", question.casefold()).encode("ascii", "ignore").decode()))
    if words & {"clima", "lluvia", "huelga", "presupuesto", "culpa", "culpable", "fraude", "predice", "pronostico"}:
        return []

    before, after = dashboard["baseline"], dashboard["current"]
    state_name = dashboard["state_name"]
    location = f"{state_name}, cohorte de compra {after['month']}"
    source_url = dashboard["source"]
    groups = {row["late"]: row for row in dashboard["groups"]}
    expected = [groups.get(flag) for flag in (0, 1)]

    def evidence(key, title, detail, method):
        return [
            {"id": key, "title": title, "text": detail, "url": source_url},
            *METHODS.sources([method]),
        ]

    if words & {"estrellas", "satisfaccion", "resena", "resenas", "calificacion", "calificaciones", "puntaje"}:
        if not all(group and group["reviews"] for group in expected):
            return []
        timely, delayed = expected
        return evidence("calificaciones", "Calificaciones observadas",
                        f"{location}. Entre pedidos con calificación, {delayed['low_reviews']} de {delayed['reviews']} tardíos "
                        f"({delayed['low_rate']:.1f} %) y {timely['low_reviews']} de {timely['reviews']} puntuales "
                        f"({timely['low_rate']:.1f} %) recibieron una o dos estrellas. Es una asociación observada.",
                        "resenas#calificaciones-bajas")
    if words & {"tramo", "etapa", "etapas", "transito", "preparacion", "transportista", "mediana", "medianas"}:
        if not all(group and group["phase_n"] for group in expected):
            return []
        timely, delayed = expected
        gaps = {"preparación": delayed["preparation"] - timely["preparation"],
                "tránsito": delayed["transit"] - timely["transit"]}
        largest_gap = max(gaps, key=lambda stage: abs(gaps[stage]))
        return evidence("etapas", "Tiempos observados por etapa",
                        f"{location}. La preparación mediana fue de {delayed['preparation']:.1f} días en tardíos y "
                        f"{timely['preparation']:.1f} en puntuales. El tránsito mediano fue de {delayed['transit']:.1f} y "
                        f"{timely['transit']:.1f} días respectivamente. Se incluyeron {delayed['phase_n']} tardíos y "
                        f"{timely['phase_n']} puntuales con fechas válidas. La mayor diferencia observada está en "
                        f"{largest_gap}. Las fechas por sí solas no identifican la causa.", "etapas#preparación-y-tránsito")
    if words & {"estado", "estados", "destino", "destinos", "concentro", "concentraron", "aportaron", "rio", "janeiro", "donde"}:
        rows = dashboard["destinations"]
        total = sum(row["delta"] for row in rows)
        largest = rows[:3] if total >= 0 else sorted(rows, key=lambda row: row["delta"])[:3]
        largest = ", ".join(f"{row['name']} ({row['delta']:+d})" for row in largest)
        rio = next((row for row in rows if row["state"] == "RJ"), None)
        rio_note = ""
        if rio and rio["rate"] is not None:
            rio_note = (f" Río de Janeiro pasó de {rio['before_late']} a {rio['after_late']} retrasos y su tasa "
                        f"fue de {rio['rate']:.1f} % en {after['month']}.")
        return evidence("destinos", "Cambio por estado de destino",
                        f"Brasil, {before['month']} a {after['month']}. Cambio neto: {total:+d} pedidos tardíos. "
                        f"Mayores aportes en la dirección del cambio: {largest}.{rio_note}", "retrasos#cambio-de-retrasos-por-estado")
    if words & {"retraso", "retrasos", "atraso", "atrasos", "tasa", "tardios", "puntualidad", "puntuales", "demora", "demoras"}:
        if before["rate"] is None or after["rate"] is None:
            return []
        return evidence("puntualidad", "Comparación de puntualidad",
                        f"{state_name}. En {before['month']} hubo {before['late']} tardíos de {before['orders']} entregas "
                        f"({before['rate']:.1f} %). En {after['month']} hubo {after['late']} de {after['orders']} "
                        f"({after['rate']:.1f} %). Cambio en el número de tardíos: {after['late'] - before['late']:+d}.",
                        "retrasos#tasa-de-retraso")
    return []
