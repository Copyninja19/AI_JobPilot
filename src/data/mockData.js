// Sample data for features that are not built yet (interview preparation).
// Resume analysis now comes from the backend.

export const mockInterviewCategories = [
  {
    id: 'priority',
    title: 'High priority questions',
    description: 'Likely to come up, based on the skills the role asks for most.',
    questions: [
      {
        id: 'p1',
        question: 'Tell me about your experience building and consuming REST APIs.',
        why: 'The job description mentions REST APIs in three places, so the interviewer will want specifics.',
        points: ['Name an API you designed and the endpoints it exposed', 'Explain how you handled errors and validation', 'Mention how you tested it'],
      },
      {
        id: 'p2',
        question: 'The role uses AWS and Docker. How would you get up to speed?',
        why: 'These are the largest gaps between your resume and the job description. A plan shows initiative.',
        points: ['Be honest about your current level', 'Describe a small project you could containerize first', 'Mention any coursework or labs you have started'],
      },
    ],
  },
  {
    id: 'technical',
    title: 'Technical questions',
    description: 'Concepts tied to the required skills.',
    questions: [
      {
        id: 't1',
        question: 'What is the difference between an inner join and a left join?',
        why: 'SQL is a required skill, and joins are a common way to check fundamentals.',
        points: ['Define each join in one sentence', 'Give a small example with two tables', 'Describe what happens to unmatched rows'],
      },
      {
        id: 't2',
        question: 'How does the React rendering cycle work, and when would you use useMemo?',
        why: 'Interviewers use this to see whether you understand performance, not only syntax.',
        points: ['Explain that state changes trigger re-renders', 'Describe memoization as a fix for expensive work only', 'Mention measuring before optimizing'],
      },
      {
        id: 't3',
        question: 'Explain the difference between an interface and an abstract class in Java.',
        why: 'Java is the primary backend language for the team.',
        points: ['Compare multiple inheritance and shared state', 'Give one case where you would pick each', 'Mention default methods in interfaces'],
      },
    ],
  },
  {
    id: 'project',
    title: 'Project questions',
    description: 'Questions about the work listed on your resume.',
    questions: [
      {
        id: 'j1',
        question: 'Walk me through the architecture of your order-tracking app.',
        why: 'It is your most relevant project, so expect follow-up questions about your design choices.',
        points: ['Start with the problem it solves', 'Describe the frontend, API, and database layers', 'Call out one trade-off you made'],
      },
      {
        id: 'j2',
        question: 'What was the hardest bug you fixed in that project?',
        why: 'This shows how you debug and whether you can explain a problem clearly.',
        points: ['Describe the symptom, then the root cause', 'Explain how you found it', 'Share what you changed to prevent it again'],
      },
    ],
  },
  {
    id: 'behavioral',
    title: 'Behavioral questions',
    description: 'How you work with a team.',
    questions: [
      {
        id: 'b1',
        question: 'Tell me about a time you disagreed with a teammate on a technical decision.',
        why: 'The team works in Agile sprints and reviews each other\'s code often.',
        points: ['Use the situation, action, result structure', 'Show that you listened to the other view', 'End with the outcome and what you learned'],
      },
      {
        id: 'b2',
        question: 'How do you prioritize when you have several deadlines close together?',
        why: 'Engineers on this team handle feature work and bug fixes in the same sprint.',
        points: ['Describe how you ask about impact and urgency', 'Give a real example', 'Mention communicating early when something might slip'],
      },
    ],
  },
];
