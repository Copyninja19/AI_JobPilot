import { Code2, FolderGit2, Target, Users } from 'lucide-react';
import PageHeader from '../components/PageHeader.jsx';
import QuestionCard from '../components/QuestionCard.jsx';
import SampleDataNotice from '../components/SampleDataNotice.jsx';
import { mockInterviewCategories } from '../data/mockData.js';

const CATEGORY_ICONS = {
  priority: Target,
  technical: Code2,
  project: FolderGit2,
  behavioral: Users,
};

export default function InterviewPrep() {
  return (
    <>
      <PageHeader
        title="Interview prep"
        description="Practice questions to get you started. Questions based on your own analysis are planned."
      />

      <SampleDataNotice>
        These questions and answer points are written by hand as samples. They are not generated yet.
      </SampleDataNotice>

      <div className="space-y-8">
        {mockInterviewCategories.map((category) => {
          const Icon = CATEGORY_ICONS[category.id];
          return (
            <section key={category.id} aria-labelledby={`${category.id}-heading`}>
              <div className="mb-3 flex items-start gap-3">
                <Icon size={20} className="mt-0.5 text-accent" aria-hidden="true" />
                <div>
                  <h2 id={`${category.id}-heading`} className="text-lg font-semibold">{category.title}</h2>
                  <p className="text-sm text-muted">{category.description}</p>
                </div>
              </div>
              <div className="panel overflow-hidden">
                {category.questions.map((item) => (
                  <QuestionCard key={item.id} question={item.question} why={item.why} points={item.points} />
                ))}
              </div>
            </section>
          );
        })}
      </div>
    </>
  );
}
