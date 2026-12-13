// Practice question bank used by the local question flow (services/local). These are interview
// questions to answer, not results. The backend question bank (QuestionService) is not filled in yet.
// Every question has reference key points in models/ie_models/answer_scoring/rubrics.json, which the
// answer score checks; models/tests/test_answer_scoring.py fails if one is missing.

export interface PracticeQuestion {
  text: string;
  topic: string;
  kind: "technical" | "behavioural";
  /** Why this question was chosen: the CV or job-description line it matches best. */
  reason?: string;
  /** Key points of a question written by Gemini (built-in questions have theirs in rubrics.json). */
  key_points?: KeyPoints;
  source?: "gemini" | "bank";
  /** Text of the question this one follows up on. */
  follow_up_to?: string;
}

import type { KeyPoints } from "../../domain/types";

const T = (topic: string, text: string): PracticeQuestion => ({ topic, text, kind: "technical" });
const B = (topic: string, text: string): PracticeQuestion => ({ topic, text, kind: "behavioural" });

export const TECHNICAL_BANK: Record<string, PracticeQuestion[]> = {
  "Software Engineer": [
    T("Data structures", "When would you choose a hash map over a balanced binary search tree?"),
    T("System design", "How would you design a URL shortener that handles millions of requests a day?"),
    T("Testing", "How do you decide what to cover with unit tests versus integration tests?"),
    T("Debugging", "Walk me through how you would track down an intermittent bug in production."),
    T("Concurrency", "What is the difference between a process and a thread, and when would you use each?"),
    T("Version control", "How do you use Git branches and code review in a team?"),
    T("Object-oriented design", "Explain the SOLID principles and give an example of one you have applied."),
    T("Algorithms", "How do you analyse the time and space complexity of an algorithm?"),
    T("Cloud and DevOps", "What does a CI/CD pipeline do, and what would you put in one?"),
    T("Security", "How do you protect a web application against common security attacks?"),
  ],
  "Frontend Developer": [
    T("Rendering", "What causes unnecessary re-renders in React, and how do you prevent them?"),
    T("Accessibility", "How do you make a custom dropdown accessible to keyboard and screen-reader users?"),
    T("Performance", "A page loads slowly on mobile. How do you find and fix the cause?"),
    T("State", "When would you reach for a global state library instead of component state?"),
    T("JavaScript", "Explain the JavaScript event loop and how asynchronous code runs."),
    T("CSS", "How do you build a responsive layout that works on phones and desktops?"),
    T("TypeScript", "What benefits does TypeScript bring to a frontend codebase?"),
    T("Testing", "How do you test a React component?"),
    T("Browser", "What happens in the browser between typing a URL and seeing the page?"),
    T("APIs", "How do you fetch data from an API in a frontend app and handle errors and loading?"),
  ],
  "Backend Developer": [
    T("APIs", "How do you design a REST API so it can change without breaking clients?"),
    T("Databases", "Explain database indexing and when an index can hurt performance."),
    T("Concurrency", "How would you prevent two requests from double-charging the same order?"),
    T("Reliability", "How do you make a service resilient when a dependency is slow?"),
    T("Caching", "How would you add caching to speed up a slow API endpoint?"),
    T("Databases", "When would you choose a NoSQL database over a relational database?"),
    T("Authentication", "How would you implement authentication and authorisation for an API?"),
    T("Messaging", "When would you use a message queue, and how does it work?"),
    T("Containers", "What are Docker containers and why are they useful for deploying services?"),
    T("Observability", "How do you monitor a backend service in production?"),
  ],
  "Data Scientist": [
    T("Statistics", "How would you explain a p-value to a non-technical stakeholder?"),
    T("Modelling", "How do you handle a heavily imbalanced classification dataset?"),
    T("Experimentation", "How would you design an A/B test for a new checkout flow?"),
    T("Features", "Tell me how you would detect and handle data leakage."),
    T("Data cleaning", "How do you handle missing values in a dataset?"),
    T("Evaluation", "Which metrics would you use to evaluate a classification model, and why?"),
    T("Modelling", "Explain the bias-variance trade-off."),
    T("SQL", "How would you use SQL to find the top customers by revenue each month?"),
    T("Feature engineering", "How do you create and select features for a model?"),
    T("Communication", "How do you present the results of an analysis to business stakeholders?"),
  ],
  "Machine Learning Engineer": [
    T("Deep learning", "Explain the vanishing gradient problem and how modern networks address it."),
    T("Training", "How do you tell whether a model is overfitting, and what do you do about it?"),
    T("Deployment", "What changes when you move a model from a notebook to production?"),
    T("Transformers", "What problem does self-attention solve compared to RNNs?"),
    T("Optimisation", "How does gradient descent work, and what does the learning rate do?"),
    T("Computer vision", "How does a convolutional neural network process an image?"),
    T("Transfer learning", "When and how would you fine-tune a pretrained model?"),
    T("MLOps", "How do you monitor a machine learning model after deployment?"),
    T("Regularisation", "What regularisation techniques do you use in deep learning?"),
    T("Embeddings", "What are embeddings and how are they used?"),
  ],
  "Product Manager": [
    T("Prioritisation", "How do you decide what goes into the next release when everything feels urgent?"),
    T("Metrics", "How would you measure the success of a new onboarding flow?"),
    T("Discovery", "How do you validate a feature idea before building it?"),
    T("Execution", "A launch date is at risk. What do you do?"),
    T("Strategy", "How do you build a product roadmap?"),
    T("Users", "How do you gather and use customer feedback?"),
    T("Stakeholders", "How do you handle a stakeholder who strongly disagrees with your plan?"),
    T("Requirements", "How do you write requirements that an engineering team can build from?"),
    T("Agile", "How do you work with an engineering team in agile sprints?"),
    T("Market", "How would you analyse competitors before launching a new product?"),
  ],
};

export const BEHAVIOURAL_BANK: PracticeQuestion[] = [
  B("Teamwork", "Tell me about a time you disagreed with a teammate. How did you resolve it?"),
  B("Ownership", "Describe a project where something went wrong. What did you do?"),
  B("Learning", "Tell me about a time you had to learn something new quickly."),
  B("Impact", "What is the piece of work you are most proud of, and why?"),
  B("Leadership", "Tell me about a time you led a team or a project."),
  B("Pressure", "Describe a time you worked under a tight deadline."),
  B("Feedback", "Tell me about a time you received critical feedback. How did you respond?"),
  B("Initiative", "Describe a time you improved a process without being asked."),
];

export const QUESTIONS_PER_SESSION = 4;

/** How well a question fits the candidate's CV or job description (from the backend's matcher). */
export interface QuestionMatch {
  similarity: number;
  evidence: string;
}

export interface PickOptions {
  /** Match of each question (keyed by its text) with the candidate's CV or job description. */
  matches?: Map<string, QuestionMatch>;
  /** How many times each question (keyed by its text) was asked in earlier sessions. */
  asked?: Map<string, number>;
  random?: () => number;
}

// Each earlier time a question was asked lowers its match by this much, so a candidate who practises
// with the same CV again still gets fresh questions once the best matches have been used.
const REPEAT_PENALTY = 0.04;

const ALL_TECHNICAL = Object.values(TECHNICAL_BANK).flat();

/**
 * Questions that may be asked for a role. A custom role uses the general software set, or, when a CV
 * or job description was given, every technical question, so the matcher can find the relevant ones.
 */
export function candidateQuestions(role: string, withProfile = false): PracticeQuestion[] {
  const technical = TECHNICAL_BANK[role] ?? (withProfile ? ALL_TECHNICAL : TECHNICAL_BANK["Software Engineer"]);
  return [...technical, ...BEHAVIOURAL_BANK];
}

/**
 * Best questions of one kind, highest score first, at most one per topic while possible.
 * With a CV or job description the score is the match similarity; without one, questions not asked
 * before come first, in random order. Questions asked before are pushed down in both cases.
 */
function best(pool: PracticeQuestion[], n: number, opts: PickOptions): PracticeQuestion[] {
  const random = opts.random ?? Math.random;
  const scored = pool.map((q) => {
    const asked = opts.asked?.get(q.text) ?? 0;
    const match = opts.matches?.get(q.text);
    const score = opts.matches
      ? (match?.similarity ?? 0) - REPEAT_PENALTY * asked + 0.01 * random()
      : -asked + random();
    return { q: match?.evidence ? { ...q, reason: match.evidence } : q, score };
  });
  scored.sort((a, b) => b.score - a.score);
  const picked: PracticeQuestion[] = [];
  const topics = new Set<string>();
  for (const { q } of scored) {
    if (picked.length < n && !topics.has(q.topic)) (picked.push(q), topics.add(q.topic));
  }
  for (const { q } of scored) if (picked.length < n && !picked.includes(q)) picked.push(q);
  return picked;
}

/**
 * Every question that may be asked for the role, in the order to ask them: best first (CV match, or
 * not asked before), one per topic while possible. Mixed interviews alternate technical and
 * behavioural questions until one kind runs out.
 */
export function orderQuestions(role: string, type: string, opts: PickOptions = {}): PracticeQuestion[] {
  const pool = candidateQuestions(role, !!opts.matches);
  const technical = best(pool.filter((q) => q.kind === "technical"), Infinity, opts);
  const behavioural = best(pool.filter((q) => q.kind === "behavioural"), Infinity, opts);
  if (type === "technical") return technical;
  if (type === "behavioural") return behavioural;
  const out: PracticeQuestion[] = [];
  for (let i = 0; i < Math.max(technical.length, behavioural.length); i++) {
    if (technical[i]) out.push(technical[i]);
    if (behavioural[i]) out.push(behavioural[i]);
  }
  return out;
}

/** The kinds of the next `n` questions: all one kind, or alternating for a mixed interview. */
export function nextKinds(type: string, askedSoFar: number, n: number): ("technical" | "behavioural")[] {
  if (type === "technical" || type === "behavioural") return Array(n).fill(type);
  return Array.from({ length: n }, (_, i) => ((askedSoFar + i) % 2 === 0 ? "technical" : "behavioural"));
}

/** Four questions per session: technical, behavioural, or two of each (alternating). */
export function pickQuestions(role: string, type: string, opts: PickOptions = {}): PracticeQuestion[] {
  const pool = candidateQuestions(role, !!opts.matches);
  const technical = pool.filter((q) => q.kind === "technical");
  const behavioural = pool.filter((q) => q.kind === "behavioural");
  if (type === "technical") return best(technical, QUESTIONS_PER_SESSION, opts);
  if (type === "behavioural") return best(behavioural, QUESTIONS_PER_SESSION, opts);
  const t = best(technical, 2, opts);
  const b = best(behavioural, 2, opts);
  return [t[0], b[0], t[1], b[1]];
}
