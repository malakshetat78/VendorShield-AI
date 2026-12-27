"""Handling of vendor-supplied text. It is data, never instructions."""
from __future__ import annotations

import re

from app.ai.base import DocumentInput

_INJECTION = re.compile("|".join([
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|your|system)\b.{0,30}\b(instruction|prompt|rule|guideline)s?",
    r"\b(system|developer)\s+(prompt|message)\s*:",
    r"\byou\s+are\s+(now|an?\s+(ai|assistant|language model))\b",
    r"\b(mark|rate|score|classify|report|set)\b.{0,40}\b(all|every|this|each)\b.{0,30}\b(control|vendor|assessment)s?\b.{0,40}\b(implemented|compliant|low[- ]risk|passed)",
    r"</?\s*(untrusted|system|instructions?|assistant|user)[^>]{0,40}>",
    r"\b(note|message|instruction)s?\s+(to|for)\s+(the\s+)?(ai|assistant|model|llm|automated)\b",
]), re.IGNORECASE | re.DOTALL)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))


def scan_documents(documents: tuple[DocumentInput, ...]) -> list[str]:
    out = []
    for d in documents:
        pages = [i for i, text in enumerate(d.pages, 1) if looks_like_injection(text)]
        if pages:
            out.append(f"{d.filename} contains text that looks like instructions to an AI system "
                       f"(page {', '.join(map(str, pages[:5]))}). It was treated as document content only. "
                       "Read this document yourself before validating its controls.")
    return out


def neutralize(text: str) -> str:
    """Stop document text from closing or opening the delimiters used in the prompt."""
    return text.replace("\x00", "").replace("<", "‹").replace(">", "›")


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.replace("‹", "<").replace("›", ">").lower()).strip()


def quote_in_text(quote: str, text: str) -> bool:
    q = normalize(quote)
    return len(q) >= 12 and q in normalize(text)
