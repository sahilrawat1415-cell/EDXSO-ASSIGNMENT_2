"""Deterministic non-LLM fallbacks and hybrid scoring formulas.

Every fallback output is explicitly marked `method = "rule"` so rule-based
results are never presented as LLM-generated intelligence.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from harvey.local_ai.embeddings import semantic_similarity
from harvey.rules.tech_detect import detect_tech

_STOPWORDS = frozenset(
    """
    a an and are as at be by for from has have he in is it its of on or our
    that the their this to was we were will with your you they them into out
    about more than over also can all any who what when where how which
    """.split()
)

_EVENT_PATTERNS = [
    (re.compile(r"\b(hiring|now hiring|open roles|careers|join our team|we'?re growing)\b", re.I), "Active hiring detected"),
    (re.compile(r"\b(new location|second office|opened|expanding|expansion|growing footprint)\b", re.I), "Expansion / new location mentioned"),
    (re.compile(r"\b(launched|introducing|new service|redesign|migration)\b", re.I), "Recent launch or operational shift mentioned"),
    (re.compile(r"\b(series [ab]|funding|acquired|partnership)\b", re.I), "Funding or partnership event mentioned"),
]

_OOO_PATTERNS = (
    "out of office", "ooo", "away from my desk", "automatic reply", "auto-reply",
    "on vacation", "annual leave", "limited access to email", "returning on",
)
_UNSUB_PATTERNS = (
    "unsubscribe", "opt out", "opt-out", "remove me", "take me off",
    "stop emailing", "stop contacting", "do not contact", "do not email", "don't email",
)
_REFERRAL_PATTERNS = (
    "reach out to", "right person", "not the right person", "my colleague",
    "handles this", "owns this", "forward this to", "cc'd", "talk to",
)
_DEFER_PATTERNS = (
    "next quarter", "q3", "q4", "q1", "q2", "not right now", "not a priority",
    "check back", "later this year", "next year", "circle back", "revisit",
)
_OBJECTION_PATTERNS = (
    "budget", "already use", "already using", "under contract", "locked in",
    "too expensive", "no bandwidth", "in-house", "existing vendor",
)
_INTEREST_PATTERNS = (
    "interested", "demo", "pricing", "send times", "calendar", "let's chat",
    "let's talk", "tuesday", "wednesday", "thursday", "sounds relevant", "tell me more",
)


def extract_top_keywords(text: str, top_k: int = 8) -> list[str]:
    tokens = [
        t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", (text or "").lower())
        if t not in _STOPWORDS
    ]
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(top_k)]


def rule_research(prospect: dict) -> dict:
    """Deterministic research extraction from saved HTML and page text."""
    raw_html = prospect.get("raw_html", "") or ""
    raw_text = prospect.get("raw_text", "") or ""
    tech = sorted(set((prospect.get("tech_stack") or []) + detect_tech(raw_html)))
    keywords = extract_top_keywords(raw_text, top_k=6)
    events = [label for pat, label in _EVENT_PATTERNS if pat.search(raw_text)]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw_text) if len(s.strip()) > 25]
    summary = " ".join(sentences[:2])[:320] if sentences else f"Stored company record for {prospect.get('company_name', 'prospect')}."

    pain_clues = []
    lower = raw_text.lower()
    if ("contact form" in lower or "call us" in lower or "request a quote" in lower) and "Calendly" not in tech:
        pain_clues.append("Relies on static forms/phone requests without self-serve online booking.")
    if ("pdf" in lower or "manual quote" in lower or "spreadsheet" in lower):
        pain_clues.append("Mentions manual quoting, PDFs, or spreadsheets in workflow.")
    if ("google ads" in lower or "paid search" in lower or "Meta Pixel" in tech or "Google Tag Manager" in tech):
        pain_clues.append("Active paid traffic or web tracking stack detected.")

    return {
        "summary": f"[Rule-based summary] {summary}",
        "tech_hints": tech or keywords[:4],
        "news": events,
        "pain_clues": pain_clues or ([f"Key themes: {', '.join(keywords[:5])}"] if keywords else []),
    }


def rule_signals(prospect: dict, candidate_signals: list[str]) -> list[dict]:
    """Match candidate ICP buying signals deterministically against stored text & tech stack."""
    raw_text = prospect.get("raw_text", "") or ""
    raw_html = prospect.get("raw_html", "") or ""
    tech = set(prospect.get("tech_stack") or []) | set(detect_tech(raw_html))
    corpus = f"{raw_text}\n{' '.join(tech)}".lower()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", raw_text) if s.strip()]

    results = []
    for sig in candidate_signals:
        sig_tokens = [
            t for t in re.findall(r"[a-z0-9]+", sig.lower())
            if len(t) > 2 and t not in _STOPWORDS
        ]
        matched_tokens = [t for t in sig_tokens if t in corpus]
        ratio = len(matched_tokens) / max(len(sig_tokens), 1)
        present = ratio >= 0.4 or (len(matched_tokens) >= 2)
        evidence = ""
        if present:
            for sent in sentences:
                sl = sent.lower()
                if any(t in sl for t in matched_tokens):
                    evidence = sent[:180]
                    break
            if not evidence and tech:
                evidence = f"Detected stack/keywords: {', '.join(sorted(tech)[:4])}"
        results.append(
            {
                "signal_name": sig,
                "status": "present" if present else "absent",
                "evidence": evidence if present else "No matching phrase in local text (rule-based check).",
                "confidence": round(min(0.85, 0.45 + ratio * 0.4), 2) if present else 0.15,
            }
        )
    return results


def rule_problem_statement(prospect: dict, product: dict, signals: list[dict]) -> str:
    present = [s for s in signals if s.get("status") == "present"]
    company = prospect.get("company_name", "This company")
    prod_name = product.get("name", "our product")
    if present:
        top = present[0]
        return (
            f"[Rule-based] {company} shows '{top['signal_name']}' ({top.get('evidence', '')[:90]}), "
            f"which {prod_name} addresses directly."
        )
    return f"[Rule-based] {company} operates in {prospect.get('industry') or 'its segment'} and may benefit from {prod_name}."


def _parse_size_number(size_str: str) -> int | None:
    nums = [int(n) for n in re.findall(r"\d+", size_str or "")]
    if not nums:
        return None
    if len(nums) >= 2:
        return (nums[0] + nums[1]) // 2
    return nums[0]


def _size_matches(prospect_size: str, icp_size: str) -> bool:
    p_num = _parse_size_number(prospect_size)
    icp_nums = [int(n) for n in re.findall(r"\d+", icp_size or "")]
    if p_num is None or not icp_nums:
        return False
    if len(icp_nums) >= 2:
        low, high = min(icp_nums[0], icp_nums[1]), max(icp_nums[0], icp_nums[1])
        return low * 0.5 <= p_num <= high * 1.5
    return abs(p_num - icp_nums[0]) <= max(25, icp_nums[0] * 0.6)


def compute_formula_score(
    prospect: dict,
    icp: dict,
    signals: list[dict],
    prospect_blob: bytes | None = None,
    icp_blob: bytes | None = None,
) -> dict:
    """Deterministic hybrid Fit (0-50) + Intent (0-50) formula backed by local embeddings + rules."""
    icp_text = " ".join(
        icp.get("industries", []) + icp.get("roles", []) + icp.get("pains", []) + icp.get("signals", [])
    )
    prospect_text = f"{prospect.get('company_name', '')} {prospect.get('industry', '')} {prospect.get('role', '')} {prospect.get('raw_text', '')[:1200]}"
    sim, sim_method = semantic_similarity(prospect_blob, icp_blob, prospect_text, icp_text)

    # Scale cosine similarity realistically (typical MiniLM B2B match lies around 0.15..0.65)
    norm_sim = max(0.0, min(1.0, (sim - 0.10) / 0.55))
    fit = norm_sim * 30.0

    p_ind = (prospect.get("industry") or "").lower()
    icp_inds = [i.lower() for i in icp.get("industries", [])]
    if p_ind and any(p_ind in i or i in p_ind or any(w in i for w in p_ind.split() if len(w) > 3) for i in icp_inds):
        fit += 12.0

    if _size_matches(prospect.get("size", ""), icp.get("company_size", "")):
        fit += 4.0

    p_role = (prospect.get("role") or "").lower()
    icp_roles = [r.lower() for r in icp.get("roles", [])]
    if p_role and any(any(w in p_role for w in r.split() if len(w) > 2) for r in icp_roles):
        fit += 4.0

    # Disqualifier check
    raw_lower = (prospect.get("raw_text") or "").lower()
    for disq in icp.get("disqualifiers", []):
        tokens = [t for t in re.findall(r"[a-z]{4,}", disq.lower()) if t not in _STOPWORDS]
        if len(tokens) >= 2 and sum(1 for t in tokens if t in raw_lower) >= len(tokens):
            fit -= 10.0
            break

    fit_score = round(max(0.0, min(50.0, fit)), 1)

    present = [s for s in signals if s.get("status") == "present"]
    raw_intent = sum(float(s.get("confidence", 0.5)) * 18.0 for s in present)
    intent_score = round(max(0.0, min(50.0, raw_intent)), 1)

    formula_total = round(max(0.0, min(100.0, fit_score + intent_score)), 1)
    tier = "A" if formula_total >= 70.0 else ("B" if formula_total >= 45.0 else "C")

    return {
        "fit_score": fit_score,
        "intent_score": intent_score,
        "formula_score": formula_total,
        "total_score": formula_total,
        "tier": tier,
        "sim": round(sim, 3),
        "sim_method": sim_method,
        "present_count": len(present),
    }


def rule_classify_reply(text: str) -> dict:
    """Deterministic keyword classifier when Ollama is unavailable."""
    lower = (text or "").lower()

    if any(p in lower for p in _UNSUB_PATTERNS):
        return {
            "label": "unsubscribe",
            "sentiment": "negative",
            "next_action": "Suppress contact immediately and mark Do-Not-Contact.",
            "confidence": 0.95,
            "rationale": "[Rule-based] Matched explicit opt-out/unsubscribe phrasing.",
        }
    if any(p in lower for p in _OOO_PATTERNS):
        return {
            "label": "out_of_office",
            "sentiment": "neutral",
            "next_action": "Pause sequence and retry after return date.",
            "confidence": 0.92,
            "rationale": "[Rule-based] Matched out-of-office / auto-responder phrasing.",
        }
    if any(p in lower for p in _REFERRAL_PATTERNS):
        return {
            "label": "referral",
            "sentiment": "neutral",
            "next_action": "Update contact to the referred colleague and send tailored intro.",
            "confidence": 0.80,
            "rationale": "[Rule-based] Matched colleague referral phrasing.",
        }
    if any(p in lower for p in _DEFER_PATTERNS):
        return {
            "label": "not_now",
            "sentiment": "neutral",
            "next_action": "Schedule follow-up task for next quarter.",
            "confidence": 0.78,
            "rationale": "[Rule-based] Matched timing deferral phrasing.",
        }
    if any(p in lower for p in _OBJECTION_PATTERNS):
        return {
            "label": "objection",
            "sentiment": "negative",
            "next_action": "Address objection with ROI / migration proof and suggest brief check-in.",
            "confidence": 0.76,
            "rationale": "[Rule-based] Matched budget or incumbent objection phrasing.",
        }
    if any(p in lower for p in _INTEREST_PATTERNS):
        return {
            "label": "interested",
            "sentiment": "positive",
            "next_action": "Send calendar options and confirm agenda for product demo.",
            "confidence": 0.82,
            "rationale": "[Rule-based] Matched demo/pricing/scheduling interest cues.",
        }
    return {
        "label": "not_now",
        "sentiment": "neutral",
        "next_action": "Review manually once local LLM is available.",
        "confidence": 0.45,
        "rationale": "[Rule-based] No strong keyword rule matched; default manual review.",
    }
