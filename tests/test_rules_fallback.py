"""Deterministic fallback and rule-engine tests (zero LLM)."""

from harvey.rules.fallbacks import (
    compute_formula_score,
    rule_classify_reply,
    rule_problem_statement,
    rule_research,
    rule_signals,
)
from harvey.rules.tech_detect import detect_tech


def test_tech_detect_extracts_markers():
    html = "<script src='https://www.googletagmanager.com/gtm.js'></script><script src='https://assets.website-files.com/wf.js'></script>"
    found = detect_tech(html)
    assert "Google Tag Manager" in found
    assert "Webflow" in found


def test_rule_research_and_signals_work_offline():
    prospect = {
        "company_name": "Apex HVAC",
        "industry": "Home Services",
        "size": "45 employees",
        "role": "Operations Director",
        "tech_stack": ["WordPress", "Google Ads"],
        "raw_html": "<script src='https://www.googletagmanager.com/gtm.js'></script>",
        "raw_text": "We serve 3 Phoenix branches. Visitors fill out a static contact form for service. Currently hiring 4 HVAC technicians.",
    }
    res = rule_research(prospect)
    assert "[Rule-based summary]" in res["summary"]
    assert "Google Tag Manager" in res["tech_hints"]
    assert any("hiring" in n.lower() for n in res["news"])

    sigs = rule_signals(prospect, ["Static contact form without online booking", "Running Google Ads"])
    assert len(sigs) == 2
    assert any(s["status"] == "present" for s in sigs)

    stmt = rule_problem_statement(prospect, {"name": "PulseDesk"}, sigs)
    assert "[Rule-based]" in stmt


def test_formula_score_clamped_and_tiered():
    prospect = {
        "company_name": "Apex HVAC",
        "industry": "Home Services",
        "size": "45 employees",
        "role": "Operations Director",
        "raw_text": "Multi-branch HVAC company using static contact forms and running Google Ads.",
    }
    icp = {
        "industries": ["Home Services"],
        "company_size": "20-100 employees",
        "roles": ["Operations Director", "Owner"],
        "pains": ["Missed phone bookings"],
        "signals": ["Static contact form"],
        "disqualifiers": ["Solo personal blog"],
    }
    signals = [
        {"signal_name": "Static contact form", "status": "present", "confidence": 0.9},
        {"signal_name": "Running Google Ads", "status": "present", "confidence": 0.85},
    ]
    score = compute_formula_score(prospect, icp, signals)
    assert 0 <= score["fit_score"] <= 50
    assert 0 <= score["intent_score"] <= 50
    assert 0 <= score["total_score"] <= 100
    assert score["tier"] in {"A", "B", "C"}


def test_rule_reply_classifier_covers_required_labels():
    assert rule_classify_reply("Please unsubscribe me and remove me from your list.")["label"] == "unsubscribe"
    assert rule_classify_reply("Automatic reply: Out of office until Monday.")["label"] == "out_of_office"
    assert rule_classify_reply("I am not the right person — please reach out to Maya.")["label"] == "referral"
    assert rule_classify_reply("Circle back next quarter around Q3.")["label"] == "not_now"
    assert rule_classify_reply("We already use an existing vendor and lack budget.")["label"] == "objection"
    assert rule_classify_reply("Interested! Send pricing and calendar times for a demo.")["label"] == "interested"


def test_semantic_similarity_clamps_negative_cosine_to_zero():
    import numpy as np
    from harvey.local_ai.embeddings import semantic_similarity

    v1 = np.array([1.0, 0.0, 0.0], dtype=np.float32).tobytes()
    v2 = np.array([-0.5, 0.5, 0.0], dtype=np.float32).tobytes()
    sim, method = semantic_similarity(v1, v2)
    assert method == "sentence-transformer"
    assert sim == 0.0
