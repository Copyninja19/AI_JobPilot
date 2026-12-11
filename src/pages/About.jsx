import PageHeader from '../components/PageHeader.jsx';

const FEATURES = [
  { text: 'Compare a resume with a job description', available: true },
  { text: 'Extract skills and requirements from both', available: true },
  { text: 'Calculate a job-match score you can understand', available: true },
  { text: 'Find missing skills and keyword gaps', available: true },
  { text: 'Check ATS keyword coverage', available: true },
  { text: 'Suggest resume improvements', available: true },
  { text: 'Generate interview questions for a specific role', available: false },
  { text: 'Recommend jobs', available: false },
  { text: 'Offer a Chrome extension', available: false },
];

const CURRENT_STACK = [
  { name: 'React, Vite, Tailwind CSS', purpose: 'Interface, build tooling, and styling' },
  { name: 'React Router and Lucide React', purpose: 'Navigation and icons' },
  { name: 'Python and FastAPI', purpose: 'Backend API' },
  { name: 'PyMuPDF', purpose: 'Reading text from uploaded resume PDFs' },
  { name: 'Google Gemini API', purpose: 'Finding matched and missing skills, strengths, and suggestions' },
  { name: 'localStorage', purpose: 'Recent analyses and theme preference' },
];

const PLANNED_STACK = [
  { name: 'Embeddings and a vector database', purpose: 'Measuring how closely text matches' },
  { name: 'A database', purpose: 'Saving analyses across devices' },
  { name: 'Job search integration', purpose: 'Recommending roles' },
  { name: 'Chrome extension', purpose: 'Analyze jobs while browsing' },
];

function StackList({ title, status, items }) {
  return (
    <section className="panel p-5">
      <h3 className="font-semibold">{title}</h3>
      <p className="mb-4 text-sm text-muted">{status}</p>
      <ul className="space-y-3">
        {items.map((item) => (
          <li key={item.name}>
            <p className="text-sm font-semibold">{item.name}</p>
            <p className="text-sm text-muted">{item.purpose}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function About() {
  return (
    <>
      <PageHeader
        title="About AI JobPilot"
        description="A tool to help job seekers understand how well their resume fits a role, and what to do about it."
      />

      <section className="panel p-5">
        <h2 className="font-semibold">Current status</h2>
        <p className="mt-2 max-w-2xl text-muted">
          Your resume text is read from the PDF by the JobPilot backend, then sent with the job description to Google's
          Gemini API, which identifies matched and missing skills and writes feedback. The match score is not chosen by
          the AI: the app calculates it from those findings with a fixed formula. Interview questions are still samples.
        </p>
      </section>

      <section className="mt-8" aria-labelledby="planned-heading">
        <h2 id="planned-heading" className="mb-3 text-lg font-semibold">What it does</h2>
        <ul className="panel divide-y divide-line">
          {FEATURES.map((feature) => (
            <li key={feature.text} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
              {feature.text}
              <span className={`chip shrink-0 ${feature.available ? 'bg-success/10 text-success' : 'bg-ink/5 text-muted'}`}>
                {feature.available ? 'Available' : 'Planned'}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-8" aria-labelledby="stack-heading">
        <h2 id="stack-heading" className="mb-3 text-lg font-semibold">Technology</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <StackList title="In use now" status="Working today" items={CURRENT_STACK} />
          <StackList title="Planned" status="Not built yet" items={PLANNED_STACK} />
        </div>
      </section>
    </>
  );
}
