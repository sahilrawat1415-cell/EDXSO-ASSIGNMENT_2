"""Pydantic structured-output schemas for all 8 local AI sales workflows."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BusinessProfileOutput(BaseModel):
    summary: str = Field(..., description="2-3 sentence summary of the business and who it serves.")
    value_props: list[str] = Field(..., description="3-5 concrete value propositions.")
    target_industries: list[str] = Field(..., description="Target B2B industries.")
    differentiators: list[str] = Field(..., description="2-4 clear differentiators.")


class DiscoveredProductItem(BaseModel):
    name: str = Field(..., description="Short product, platform, or offering name.")
    description: str = Field(..., description="1-2 sentence description grounded in the text.")
    price_band: str = Field(default="", description="Pricing tier if mentioned, else 'Enterprise / Custom' or empty.")
    features: list[str] = Field(default_factory=list, description="2-4 concrete capabilities supported by the text.")


class ProductDiscoveryOutput(BaseModel):
    products: list[DiscoveredProductItem] = Field(..., description="1 to 5 commercial products extracted from the company text.")


class ICPOutput(BaseModel):
    industries: list[str] = Field(..., description="Best-fit industries for this product.")
    company_size: str = Field(..., description="Ideal employee headcount range, e.g. '20-250 employees'.")
    roles: list[str] = Field(..., description="Target buyer titles / decision-makers.")
    pains: list[str] = Field(..., description="Key operational pains this product solves.")
    buying_signals: list[str] = Field(..., description="Observable triggers indicating active need.")
    disqualifiers: list[str] = Field(..., description="Reasons a company is a poor fit.")


class ProspectResearchOutput(BaseModel):
    summary: str = Field(..., description="Concise summary of what the prospect does and how it operates.")
    tech_hints: list[str] = Field(..., description="Technologies, platforms, or workflows observed in text.")
    recent_events: list[str] = Field(..., description="Hiring, expansion, launches, or operational news in text.")
    pain_clues: list[str] = Field(..., description="Potential gaps or friction relevant to the product.")


class SignalEvaluationItem(BaseModel):
    signal_name: str
    status: Literal["present", "absent"]
    evidence: str = Field(..., description="Short direct quote or concrete observation from the prospect data.")
    confidence: float = Field(..., ge=0.0, le=1.0)


class SignalClassificationOutput(BaseModel):
    signals: list[SignalEvaluationItem] = Field(..., min_length=1)


class ProblemStatementOutput(BaseModel):
    problem_statement: str = Field(..., description="1-2 sentence prospect-specific pain statement linked to the product.")


class EmailDraftOutput(BaseModel):
    subject: str = Field(..., description="Short, specific, non-spammy subject line.")
    body: str = Field(..., description="Personalised outbound email under 120 words.")
    personalisation_points: list[str] = Field(..., description="Exact prospect facts referenced in the email.")


class ScoringAdjustmentOutput(BaseModel):
    adjustment: float = Field(..., ge=-10.0, le=10.0, description="Small adjustment in [-10, +10] to formula score.")
    rationale: str = Field(..., description="One concise paragraph justifying the score and tier.")


class ReplyClassificationOutput(BaseModel):
    label: Literal["interested", "objection", "not_now", "unsubscribe", "out_of_office", "referral"]
    sentiment: Literal["positive", "neutral", "negative"]
    next_action: str = Field(..., description="Recommended next step for the sales rep.")
    confidence: float = Field(..., ge=0.0, le=1.0)
    rationale: str = Field(..., description="Brief explanation referencing the reply text.")
