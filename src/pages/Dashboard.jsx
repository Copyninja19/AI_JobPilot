import { ArrowRight, FileSearch } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { formatDate, getScoreStyle } from '../utils/format.js';
import { getAnalysisCount, getRecentAnalyses } from '../utils/storage.js';

function average(numbers) {
  if (numbers.length === 0) return 0;
  return Math.round(numbers.reduce((sum, value) => sum + value, 0) / numbers.length);
}

export default function Dashboard() {
  // Read once on first render. localStorage is synchronous.
  const recentAnalyses = getRecentAnalyses();

  const stats = [
    { label: 'Jobs analyzed', value: getAnalysisCount() },
    { label: 'Average match score', value: `${average(recentAnalyses.map((item) => item.score))}%` },
    { label: 'Skills identified', value: recentAnalyses.reduce((sum, item) => sum + item.skillsFound, 0) },
  ];

  return (
    <>
      <PageHeader
        title="Welcome back"
        description="Compare your resume with a job description to see where you match and what to improve."
      >
        <Link to="/analyze" className="btn-primary">
          <FileSearch size={16} aria-hidden="true" />
          Analyze a job
        </Link>
      </PageHeader>

      <dl className="panel grid divide-y divide-line sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {stats.map((stat) => (
          <div key={stat.label} className="p-5">
            <dt className="text-sm text-muted">{stat.label}</dt>
            <dd className="mt-1 text-3xl font-bold tabular-nums tracking-tight">{stat.value}</dd>
          </div>
        ))}
      </dl>

      <section className="mt-10" aria-labelledby="recent-heading">
        <h2 id="recent-heading" className="mb-3 text-lg font-semibold">Recent analyses</h2>

        {recentAnalyses.length === 0 ? (
          <div className="panel px-6 py-10 text-center">
            <p className="font-semibold">No analyses yet</p>
            <p className="mt-1 text-sm text-muted">Analyze your first job to see it listed here.</p>
          </div>
        ) : (
          <ul className="panel divide-y divide-line">
            {recentAnalyses.map((item) => (
              <li key={item.id}>
                <Link to={`/results?id=${item.id}`} className="flex items-center gap-4 px-5 py-4 transition-colors hover:bg-ink/5">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{item.role}</p>
                    <p className="truncate text-sm text-muted">
                      {item.result.matched_skills.length} matched · {item.result.missing_skills.length} missing skills
                    </p>
                  </div>
                  <span className="hidden text-sm text-muted sm:block">{formatDate(item.analyzedOn)}</span>
                  <span className={`chip tabular-nums ${getScoreStyle(item.score).soft} ${getScoreStyle(item.score).text}`}>
                    {item.score}% match
                  </span>
                  <ArrowRight size={16} className="text-muted" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
