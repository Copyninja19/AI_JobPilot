import { AlertTriangle, FileText, ListChecks, MessagesSquare, ThumbsUp, Briefcase } from 'lucide-react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import ImprovementList from '../components/ImprovementList.jsx';
import InsightList from '../components/InsightList.jsx';
import MatchScore from '../components/MatchScore.jsx';
import PageHeader from '../components/PageHeader.jsx';
import ScoreBar from '../components/ScoreBar.jsx';
import ScoreFactors from '../components/ScoreFactors.jsx';
import ATSConcepts from '../components/ATSConcepts.jsx';
import SkillEvidence from '../components/SkillEvidence.jsx';
import SkillMatch from '../components/SkillMatch.jsx';
import JobRequirements from '../components/JobRequirements.jsx';
import { formatDate } from '../utils/format.js';
import { getAnalysis } from '../utils/storage.js';

function NoAnalysis() {
  return (
    <>
      <PageHeader title="Results" />
      <div className="panel px-6 py-12 text-center">
        <FileText size={28} className="mx-auto text-muted" aria-hidden="true" />
        <p className="mt-3 font-semibold">No analysis to show</p>
        <p className="mt-1 text-sm text-muted">Analyze a resume against a job description to see your results here.</p>
        <Link to="/analyze" className="btn-primary mt-5">Analyze a job</Link>
      </div>
    </>
  );
}

export default function Results() {
  const { state } = useLocation();
  const [searchParams] = useSearchParams();

  // Right after an analysis we receive it directly. Otherwise load it from storage:
  // /results?id=... for a specific one, or the latest.
  const entry = state?.entry ?? getAnalysis(searchParams.get('id'));
  if (!entry) return <NoAnalysis />;

  const analysis = entry.result;

  return (
    <>
      <PageHeader title={analysis.target_role} description={`Analyzed on ${formatDate(entry.analyzedOn)}`}>
        <Link to="/analyze" className="btn-secondary">Analyze another job</Link>
        <Link to="/interview-prep" className="btn-primary">
          <MessagesSquare size={16} aria-hidden="true" />
          Interview prep
        </Link>
      </PageHeader>

      <section aria-label="Match scores" className="panel flex flex-col items-center gap-8 p-6 md:flex-row md:items-center">
        <div className="flex shrink-0 flex-col items-center gap-3">
          <MatchScore score={analysis.overall_score} />
          <p className="max-w-[11rem] text-center text-xs leading-snug text-muted">
            Match Score is an estimate of resume-to-job alignment and does not represent hiring probability.
          </p>
        </div>
        <div className="grid w-full gap-5 sm:grid-cols-2">
          {analysis.score_breakdown.map((component) => (
            <ScoreBar
              key={component.label}
              label={component.label}
              value={component.value}
              detail={component.detail}
              earned={component.earned}
              maxPoints={component.max_points}
            />
          ))}
        </div>
      </section>

      {analysis.score_factors === undefined && (
        <p className="mt-3 text-xs text-muted">
          This analysis was saved before score explanations were added. Analyze again to see why you scored this way and how to improve.
        </p>
      )}

      <ScoreFactors score={analysis.overall_score} factors={analysis.score_factors} />
      <ImprovementList improvements={analysis.improvements} />

      <JobRequirements requirements={analysis.job_requirements} />

      <section className="panel mt-6 p-5" aria-labelledby="summary-heading">
        <h2 id="summary-heading" className="font-semibold">Candidate summary</h2>
        <p className="mt-2 leading-relaxed">{analysis.candidate_summary}</p>
      </section>

      <section className="mt-8" aria-labelledby="skills-heading">
        <h2 id="skills-heading" className="mb-3 text-lg font-semibold">Skills</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <SkillMatch
            tone="matched"
            title="Matched skills"
            description="Relevant to the job and shown on your resume, including preferred skills. Multiple demonstrated options can appear here while an explicit “or” group counts once in the score."
            skills={analysis.matched_skills.map((item) => ({ name: item.skill, detail: item.evidence }))}
            emptyText="No matching skills were found."
          />
          <SkillMatch
            tone="missing"
            title="Missing skills"
            description="A capability the job appears to require that your resume does not clearly show."
            skills={analysis.missing_skills
              .filter((item) => item.requirement_status !== 'alternative')
              .map((item) => ({ name: item.skill, importance: item.importance }))}
            emptyText="No independent missing skills were found. Options for OR requirements are shown in Job requirements."
          />
        </div>
      </section>

      <SkillEvidence
        available={analysis.skill_evidence_available === true}
        matchedSkills={analysis.matched_skills}
        missingSkills={analysis.missing_skills}
      />

      <ATSConcepts concepts={analysis.ats_concepts} matchedKeywords={analysis.ats_keywords} keywordGaps={analysis.keyword_gaps} />

      <section className="mt-8 grid gap-4 md:grid-cols-2" aria-label="Strengths and weaknesses">
        <InsightList title="Resume strengths" icon={ThumbsUp} iconClass="text-success" items={analysis.resume_strengths} />
        <InsightList title="Resume weaknesses" icon={AlertTriangle} iconClass="text-warning" items={analysis.resume_weaknesses} />
      </section>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <InsightList title="Relevant experience" icon={Briefcase} iconClass="text-accent" items={analysis.relevant_experience} />
        <InsightList title="Recommendations" icon={ListChecks} iconClass="text-accent" items={analysis.recommendations} />
      </div>
    </>
  );
}
