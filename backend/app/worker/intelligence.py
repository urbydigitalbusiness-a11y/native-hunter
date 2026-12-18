from __future__ import annotations

import re
from typing import Any


RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("trading_cfd", ("cfd", "forex", "trading", "broker", "operar", "inversiones", "invertir", "mercados")),
    ("investing", ("acciones", "stocks", "etf", "portfolio", "cartera", "inversion")),
    ("crypto", ("bitcoin", "ethereum", "cripto", "crypto", "blockchain")),
    ("loans", ("prestamo", "préstamo", "credito", "crédito", "cuota", "financiacion", "financiación")),
    ("payments", ("billetera", "wallet", "pagos", "mercado pago", "transferencias")),
    ("insurance", ("seguro", "seguros", "cobertura", "poliza", "póliza")),
)

ANGLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("income_opportunity", ("ingresos", "ganancias", "renta", "ganar dinero", "oportunidad")),
    ("ease_of_use", ("facil", "fácil", "simple", "en minutos", "desde casa")),
    ("brand_association", ("mercado pago", "mercadolibre", "apple", "nvidia", "tesla", "disney")),
    ("urgency", ("hoy", "ahora", "ultimo", "último", "limitado", "urgente")),
    ("education", ("guia", "guía", "aprende", "como funciona", "cómo funciona", "explicado")),
)


def _fold(value: str) -> str:
    value = value.lower()
    value = value.translate(str.maketrans({"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u"}))
    return re.sub(r"\\s+", " ", value)


def classify_offer_signals(
    title: str | None,
    description: str | None,
    destination_metadata: dict[str, Any] | None = None,
    destination_domain: str | None = None,
) -> dict[str, Any]:
    """Return transparent, conservative hints; never assert an advertiser or create an offer."""
    metadata = destination_metadata or {}
    parts = [
        title or "",
        description or "",
        str(metadata.get("title") or ""),
        str(metadata.get("description") or ""),
        str(metadata.get("og_title") or ""),
        str(metadata.get("og_description") or ""),
        destination_domain or "",
    ]
    text = _fold(" ".join(parts))
    matches: list[tuple[str, int]] = []
    for category, terms in RULES:
        hits = sum(1 for term in terms if _fold(term) in text)
        if hits:
            matches.append((category, hits))
    matches.sort(key=lambda item: (-item[1], item[0]))
    subvertical = matches[0][0] if matches else None
    vertical = "finance" if matches else None

    angle = None
    for candidate, terms in ANGLE_RULES:
        if any(_fold(term) in text for term in terms):
            angle = candidate
            break

    country_code = "AR" if any(term in text for term in ("argentina", "argentino", "pesos argentinos")) or re.search(r"\\bars\\b", text) else None
    total_hits = sum(hits for _, hits in matches)
    confidence = 0.0
    if subvertical:
        confidence = min(0.85, 0.45 + 0.1 * (matches[0][1] - 1) + 0.05 * min(total_hits - 1, 3))

    return {
        "vertical": vertical,
        "subvertical": subvertical,
        "angle": angle,
        "country_code": country_code,
        "confidence": round(confidence, 2),
        "source": "heuristic_rules_v1",
        "status": "suggested" if subvertical else "unclassified",
        "matched_categories": [category for category, _ in matches],
    }
