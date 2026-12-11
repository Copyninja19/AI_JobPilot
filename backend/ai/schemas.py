"""Data shapes shared by the analyzer, the scorer, and the API response."""

from typing import Literal

from pydantic import BaseModel, Field


class MatchedSkill(BaseModel):
    skill: str
    evidence: str = Field(description="Short phrase showing where the resume demonstrates this skill.")


class MissingSkill(BaseModel):
    skill: str
    importance: Literal["high", "medium", "low"]
    status: Literal["indirect", "not_demonstrated"] = Field(
        default="not_demonstrated",
        description="Whether the resume has related but insufficient evidence for this missing skill.",
    )
    evidence: str | None = Field(
        default=None,
        description="An exact short excerpt from the resume supporting indirect evidence; null when none exists.",
    )
    # Skill Evidence remains about demonstrated capability. This flag only controls
    # whether an absent alternative is an independent job requirement gap.
    requirement_status: Literal["required", "alternative"] = "required"


class ATSConcept(BaseModel):
    """One canonical ATS term and its deterministic match classification."""

    display_name: str
    normalized_key: str
    aliases: list[str] = Field(default_factory=list)
    source_phrases: list[str] = Field(default_factory=list)
    match_type: Literal["exact", "alias", "none"] = "none"
    context: Literal["strong", "exposure", "non_evidence", "absent"]
    matched_phrase: str | None = None
    evidence_excerpt: str | None = None


class GeminiJobRequirement(BaseModel):
    """Job requirement fields requested from the model; normalized fields are added locally."""

    name: str
    kind: Literal["skill", "responsibility", "qualification", "education"]
    tier: Literal["core_required", "preferred", "optional", "unclear"] = "unclear"
    source_text: str
    # Explicit alternatives (for example Java or Python) are one requirement group.
    alternatives: list[str] = Field(default_factory=list)


class JobRequirement(GeminiJobRequirement):
    """Sourced and normalized job structure; descriptive and not used by scoring."""

    source_phrases: list[str] = Field(default_factory=list)
    # Filled by deterministic analyzer normalization; never supplied as authoritative by Gemini.
    canonical_skill_keys: list[str] = Field(default_factory=list)
    canonical_skill_names: list[str] = Field(default_factory=list)
    canonical_skill_alias_keys: list[str] = Field(default_factory=list)
    skill_link_mode: Literal["single", "all", "any"] = "single"
    skill_status: Literal["matched", "missing", "partial", "not_assessed"] = "not_assessed"


class GeminiOutput(BaseModel):
    """Exactly the structured analysis Gemini is asked to return."""

    candidate_summary: str = Field(description="Two or three sentences summarizing the candidate.")
    target_role: str = Field(description="Job title inferred from the job description.")
    matched_skills: list[MatchedSkill]
    missing_skills: list[MissingSkill]
    relevant_experience: list[str] = Field(description="Resume experiences or projects relevant to the role.")
    resume_strengths: list[str]
    resume_weaknesses: list[str]
    ats_keywords: list[str] = Field(description="Selected important job concepts Gemini initially believes appear on the resume; the application reclassifies them.")
    keyword_gaps: list[str] = Field(description="Remaining selected job concepts; together with ats_keywords this list contains every selected concept once.")
    recommendations: list[str]
    job_requirements: list[GeminiJobRequirement] = Field(
        default_factory=list,
        description="Sourced job requirements separated into skills, responsibilities, qualifications, and education.",
    )


class GeminiAnalysis(GeminiOutput):
    """Application-normalized analysis. ATS concepts are added after Gemini returns."""

    ats_concepts: list[ATSConcept] = Field(default_factory=list)
    job_requirements: list[JobRequirement] = Field(default_factory=list)


class ScoreComponent(BaseModel):
    key: Literal["matched_skills", "required_skills_coverage", "ats_keyword_coverage", "relevant_experience"]
    label: str
    value: int = Field(ge=0, le=100, description="Percentage of this component's points that was earned.")
    earned: float = Field(ge=0, description="Points earned in this component.")
    max_points: int = Field(gt=0, description="Points available in this component.")
    detail: str


class ScoreFactor(BaseModel):
    """One reason behind the score, written from the analysis data (no AI involved)."""

    tone: Literal["positive", "negative"]
    title: str
    detail: str


class Improvement(BaseModel):
    """One suggested change, with an estimate of its effect on the score (no AI involved)."""

    priority: Literal["high", "medium", "low"]
    title: str
    detail: str
    skills: list[str] = Field(description="Missing skills this change would address.")
    keywords: list[str] = Field(description="Keyword gaps this change would address.")
    impact_min: float = Field(ge=0)
    impact_max: float = Field(ge=0)
    impact_label: str = Field(description='Readable range such as "+2-3 pts". An estimate, not a promise.')


class AnalyzeRequest(BaseModel):
    # Defaults let us return friendly "empty" messages instead of a raw validation error.
    resume_text: str = ""
    job_description: str = ""


class AnalyzeResponse(GeminiAnalysis):
    overall_score: int = Field(ge=0, le=100)
    score_breakdown: list[ScoreComponent]
    score_factors: list[ScoreFactor] = []
    improvements: list[Improvement] = []
    skill_evidence_available: bool = True
