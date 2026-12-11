const STATUS_PRESENTATION = {
  demonstrated: { label: 'Demonstrated', className: 'bg-success/10 text-success' },
  indirect: { label: 'Indirect', className: 'bg-warning/10 text-warning' },
  not_demonstrated: { label: 'Not demonstrated', className: 'bg-ink/5 text-muted' },
};

export default function SkillEvidence({ available, matchedSkills = [], missingSkills = [] }) {
  if (!available) {
    return (
      <section className="panel mt-6 p-5" aria-labelledby="skill-evidence-heading">
        <h2 id="skill-evidence-heading" className="font-semibold">Skill evidence</h2>
        <p className="mt-2 text-sm text-muted">Re-analyze this saved result to generate skill evidence.</p>
      </section>
    );
  }

  const rows = [
    ...matchedSkills.map((item) => ({ ...item, status: 'demonstrated' })),
    ...missingSkills.map((item) => ({ ...item, status: item.status ?? 'not_demonstrated' })),
  ];

  return (
    <section className="panel mt-6 p-5" aria-labelledby="skill-evidence-heading">
      <h2 id="skill-evidence-heading" className="font-semibold">Skill evidence</h2>
      <p className="mt-1 text-sm text-muted">Evidence status reflects what the resume supports. Related technologies do not count as proof of a skill.</p>
      {rows.length === 0 ? (
        <p className="mt-4 text-sm text-muted">No job skills were identified for evidence review.</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead>
              <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <th scope="col" className="px-3 py-2">Skill</th>
                <th scope="col" className="px-3 py-2">Status</th>
                <th scope="col" className="px-3 py-2">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((item, index) => {
                const status = STATUS_PRESENTATION[item.status] ?? STATUS_PRESENTATION.not_demonstrated;
                const evidence = item.status === 'not_demonstrated'
                  ? 'No clear evidence found in the resume.'
                  : item.evidence ?? 'The source excerpt is not stored in saved analyses to protect resume privacy.';
                return (
                  <tr key={`${item.skill}-${index}`} className="border-b border-line last:border-0">
                    <th scope="row" className="px-3 py-3 align-top font-semibold">{item.skill}</th>
                    <td className="px-3 py-3 align-top">
                      <span className={`chip ${status.className}`}>{status.label}</span>
                    </td>
                    <td className="px-3 py-3 align-top text-muted">{evidence || 'No verifiable resume excerpt was provided.'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
