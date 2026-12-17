// Practice question bank used by the local question flow (services/local). These are interview
// questions to answer, not results. The backend question bank (QuestionService) is not filled in yet.
// Every question has reference key points in models/ie_models/answer_scoring/rubrics.json, which the
// answer score checks; models/tests/test_answer_scoring.py fails if one is missing.

export interface PracticeQuestion { // one built-in question
  text: string; // its text
  topic: string; // its topic
  kind: "technical" | "behavioural"; // its kind
  /** Why this question was chosen: the CV or job-description line it matches best. */
  reason?: string; // why it was chosen
  /** Key points of a question written by Gemini (built-in questions have theirs in rubrics.json). */
  key_points?: KeyPoints; // its key points
  source?: "gemini" | "bank"; // who wrote it
  /** Text of the question this one follows up on. */
  follow_up_to?: string; // the question before it, for follow-ups
} // end of PracticeQuestion

import type { KeyPoints } from "../../domain/types"; // load the type KeyPoints from our own "types" file

const T = (topic: string, text: string): PracticeQuestion => ({ topic, text, kind: "technical" }); // short helper to write a technical question
const B = (topic: string, text: string): PracticeQuestion => ({ topic, text, kind: "behavioural" }); // short helper to write a behavioural question

export const TECHNICAL_BANK: Record<string, PracticeQuestion[]> = { // technical questions for each job role
  "Software Engineer": [ // questions for software engineers
    T("Data structures", "When would you choose a hash map over a balanced binary search tree?"), // technical question, topic: Data structures
    T("System design", "How would you design a URL shortener that handles millions of requests a day?"), // technical question, topic: System design
    T("Testing", "How do you decide what to cover with unit tests versus integration tests?"), // technical question, topic: Testing
    T("Debugging", "Walk me through how you would track down an intermittent bug in production."), // technical question, topic: Debugging
    T("Concurrency", "What is the difference between a process and a thread, and when would you use each?"), // technical question, topic: Concurrency
    T("Version control", "How do you use Git branches and code review in a team?"), // technical question, topic: Version control
    T("Object-oriented design", "Explain the SOLID principles and give an example of one you have applied."), // technical question, topic: Object-oriented design
    T("Algorithms", "How do you analyse the time and space complexity of an algorithm?"), // technical question, topic: Algorithms
    T("Cloud and DevOps", "What does a CI/CD pipeline do, and what would you put in one?"), // technical question, topic: Cloud and DevOps
    T("Security", "How do you protect a web application against common security attacks?"), // technical question, topic: Security
  ], // end of this part
  "Frontend Developer": [ // questions for frontend developers
    T("Rendering", "What causes unnecessary re-renders in React, and how do you prevent them?"), // technical question, topic: Rendering
    T("Accessibility", "How do you make a custom dropdown accessible to keyboard and screen-reader users?"), // technical question, topic: Accessibility
    T("Performance", "A page loads slowly on mobile. How do you find and fix the cause?"), // technical question, topic: Performance
    T("State", "When would you reach for a global state library instead of component state?"), // technical question, topic: State
    T("JavaScript", "Explain the JavaScript event loop and how asynchronous code runs."), // technical question, topic: JavaScript
    T("CSS", "How do you build a responsive layout that works on phones and desktops?"), // technical question, topic: CSS
    T("TypeScript", "What benefits does TypeScript bring to a frontend codebase?"), // technical question, topic: TypeScript
    T("Testing", "How do you test a React component?"), // technical question, topic: Testing
    T("Browser", "What happens in the browser between typing a URL and seeing the page?"), // technical question, topic: Browser
    T("APIs", "How do you fetch data from an API in a frontend app and handle errors and loading?"), // technical question, topic: APIs
  ], // end of this part
  "Backend Developer": [ // questions for backend developers
    T("APIs", "How do you design a REST API so it can change without breaking clients?"), // technical question, topic: APIs
    T("Databases", "Explain database indexing and when an index can hurt performance."), // technical question, topic: Databases
    T("Concurrency", "How would you prevent two requests from double-charging the same order?"), // technical question, topic: Concurrency
    T("Reliability", "How do you make a service resilient when a dependency is slow?"), // technical question, topic: Reliability
    T("Caching", "How would you add caching to speed up a slow API endpoint?"), // technical question, topic: Caching
    T("Databases", "When would you choose a NoSQL database over a relational database?"), // technical question, topic: Databases
    T("Authentication", "How would you implement authentication and authorisation for an API?"), // technical question, topic: Authentication
    T("Messaging", "When would you use a message queue, and how does it work?"), // technical question, topic: Messaging
    T("Containers", "What are Docker containers and why are they useful for deploying services?"), // technical question, topic: Containers
    T("Observability", "How do you monitor a backend service in production?"), // technical question, topic: Observability
  ], // end of this part
  "Data Scientist": [ // questions for data scientists
    T("Statistics", "How would you explain a p-value to a non-technical stakeholder?"), // technical question, topic: Statistics
    T("Modelling", "How do you handle a heavily imbalanced classification dataset?"), // technical question, topic: Modelling
    T("Experimentation", "How would you design an A/B test for a new checkout flow?"), // technical question, topic: Experimentation
    T("Features", "Tell me how you would detect and handle data leakage."), // technical question, topic: Features
    T("Data cleaning", "How do you handle missing values in a dataset?"), // technical question, topic: Data cleaning
    T("Evaluation", "Which metrics would you use to evaluate a classification model, and why?"), // technical question, topic: Evaluation
    T("Modelling", "Explain the bias-variance trade-off."), // technical question, topic: Modelling
    T("SQL", "How would you use SQL to find the top customers by revenue each month?"), // technical question, topic: SQL
    T("Feature engineering", "How do you create and select features for a model?"), // technical question, topic: Feature engineering
    T("Communication", "How do you present the results of an analysis to business stakeholders?"), // technical question, topic: Communication
  ], // end of this part
  "Machine Learning Engineer": [ // questions for machine learning engineers
    T("Deep learning", "Explain the vanishing gradient problem and how modern networks address it."), // technical question, topic: Deep learning
    T("Training", "How do you tell whether a model is overfitting, and what do you do about it?"), // technical question, topic: Training
    T("Deployment", "What changes when you move a model from a notebook to production?"), // technical question, topic: Deployment
    T("Transformers", "What problem does self-attention solve compared to RNNs?"), // technical question, topic: Transformers
    T("Optimisation", "How does gradient descent work, and what does the learning rate do?"), // technical question, topic: Optimisation
    T("Computer vision", "How does a convolutional neural network process an image?"), // technical question, topic: Computer vision
    T("Transfer learning", "When and how would you fine-tune a pretrained model?"), // technical question, topic: Transfer learning
    T("MLOps", "How do you monitor a machine learning model after deployment?"), // technical question, topic: MLOps
    T("Regularisation", "What regularisation techniques do you use in deep learning?"), // technical question, topic: Regularisation
    T("Embeddings", "What are embeddings and how are they used?"), // technical question, topic: Embeddings
  ], // end of this part
  "Product Manager": [ // questions for product managers
    T("Prioritisation", "How do you decide what goes into the next release when everything feels urgent?"), // technical question, topic: Prioritisation
    T("Metrics", "How would you measure the success of a new onboarding flow?"), // technical question, topic: Metrics
    T("Discovery", "How do you validate a feature idea before building it?"), // technical question, topic: Discovery
    T("Execution", "A launch date is at risk. What do you do?"), // technical question, topic: Execution
    T("Strategy", "How do you build a product roadmap?"), // technical question, topic: Strategy
    T("Users", "How do you gather and use customer feedback?"), // technical question, topic: Users
    T("Stakeholders", "How do you handle a stakeholder who strongly disagrees with your plan?"), // technical question, topic: Stakeholders
    T("Requirements", "How do you write requirements that an engineering team can build from?"), // technical question, topic: Requirements
    T("Agile", "How do you work with an engineering team in agile sprints?"), // technical question, topic: Agile
    T("Market", "How would you analyse competitors before launching a new product?"), // technical question, topic: Market
  ], // end of this part
}; // end of TECHNICAL_BANK

export const BEHAVIOURAL_BANK: PracticeQuestion[] = [ // behavioural questions for every role
  B("Teamwork", "Tell me about a time you disagreed with a teammate. How did you resolve it?"), // behavioural question, topic: Teamwork
  B("Ownership", "Describe a project where something went wrong. What did you do?"), // behavioural question, topic: Ownership
  B("Learning", "Tell me about a time you had to learn something new quickly."), // behavioural question, topic: Learning
  B("Impact", "What is the piece of work you are most proud of, and why?"), // behavioural question, topic: Impact
  B("Leadership", "Tell me about a time you led a team or a project."), // behavioural question, topic: Leadership
  B("Pressure", "Describe a time you worked under a tight deadline."), // behavioural question, topic: Pressure
  B("Feedback", "Tell me about a time you received critical feedback. How did you respond?"), // behavioural question, topic: Feedback
  B("Initiative", "Describe a time you improved a process without being asked."), // behavioural question, topic: Initiative
]; // end of BEHAVIOURAL_BANK

export const QUESTIONS_PER_SESSION = 4; // four questions in a session with a fixed number

/** How well a question fits the candidate's CV or job description (from the backend's matcher). */
export interface QuestionMatch { // how well a question fits the CV
  similarity: number; // the score
  evidence: string; // the line of the CV that fits
} // end of QuestionMatch

export interface PickOptions { // settings for choosing questions
  /** Match of each question (keyed by its text) with the candidate's CV or job description. */
  matches?: Map<string, QuestionMatch>; // the match of each question
  /** How many times each question (keyed by its text) was asked in earlier sessions. */
  asked?: Map<string, number>; // how often each was asked before
  random?: () => number; // the source of random numbers
} // end of PickOptions

// Each earlier time a question was asked lowers its match by this much, so a candidate who practises
// with the same CV again still gets fresh questions once the best matches have been used.
const REPEAT_PENALTY = 0.04; // lower the score by 0.04 for each earlier time

const ALL_TECHNICAL = Object.values(TECHNICAL_BANK).flat(); // all technical questions in one list

/**
 * Questions that may be asked for a role. A custom role uses the general software set, or, when a CV
 * or job description was given, every technical question, so the matcher can find the relevant ones.
 */
export function candidateQuestions(role: string, withProfile = false): PracticeQuestion[] { // the questions possible for a role
  const technical = TECHNICAL_BANK[role] ?? (withProfile ? ALL_TECHNICAL : TECHNICAL_BANK["Software Engineer"]); // the role's own questions, or all, or the software ones
  return [...technical, ...BEHAVIOURAL_BANK]; // together with the behavioural ones
} // end of candidateQuestions function

/**
 * Best questions of one kind, highest score first, at most one per topic while possible.
 * With a CV or job description the score is the match similarity; without one, questions not asked
 * before come first, in random order. Questions asked before are pushed down in both cases.
 */
function best(pool: PracticeQuestion[], n: number, opts: PickOptions): PracticeQuestion[] { // choose the best questions
  const random = opts.random ?? Math.random; // the given random numbers, or the normal ones
  const scored = pool.map((q) => { // give every question a score
    const asked = opts.asked?.get(q.text) ?? 0; // how often it was asked
    const match = opts.matches?.get(q.text); // its match with the CV
    const score = opts.matches // is there a CV?
      ? (match?.similarity ?? 0) - REPEAT_PENALTY * asked + 0.01 * random() // match, minus repeats, plus a little chance
      : -asked + random(); // without a CV: new ones first, in random order
    return { q: match?.evidence ? { ...q, reason: match.evidence } : q, score }; // keep the fitting CV line and the score
  }); // end of scored
  scored.sort((a, b) => b.score - a.score); // best first
  const picked: PracticeQuestion[] = []; // the chosen questions
  const topics = new Set<string>(); // the topics already used
  for (const { q } of scored) { // first go: one question per topic
    if (picked.length < n && !topics.has(q.topic)) (picked.push(q), topics.add(q.topic)); // take it if its topic is new
  } // end of this loop
  for (const { q } of scored) if (picked.length < n && !picked.includes(q)) picked.push(q); // second go: fill up with the rest
  return picked; // give back the chosen ones
} // end of best function

/**
 * Every question that may be asked for the role, in the order to ask them: best first (CV match, or
 * not asked before), one per topic while possible. Mixed interviews alternate technical and
 * behavioural questions until one kind runs out.
 */
export function orderQuestions(role: string, type: string, opts: PickOptions = {}): PracticeQuestion[] { // put all questions in the order to ask them
  const pool = candidateQuestions(role, !!opts.matches); // all possible questions
  const technical = best(pool.filter((q) => q.kind === "technical"), Infinity, opts); // the technical ones, best first
  const behavioural = best(pool.filter((q) => q.kind === "behavioural"), Infinity, opts); // the behavioural ones, best first
  if (type === "technical") return technical; // only technical ones are wanted
  if (type === "behavioural") return behavioural; // only behavioural ones are wanted
  const out: PracticeQuestion[] = []; // the mixed list
  for (let i = 0; i < Math.max(technical.length, behavioural.length); i++) { // go through both lists together
    if (technical[i]) out.push(technical[i]); // add a technical one
    if (behavioural[i]) out.push(behavioural[i]); // add a behavioural one
  } // end of this loop
  return out; // give back the result
} // end of orderQuestions function

/** The kinds of the next `n` questions: all one kind, or alternating for a mixed interview. */
export function nextKinds(type: string, askedSoFar: number, n: number): ("technical" | "behavioural")[] { // which kinds come next
  if (type === "technical" || type === "behavioural") return Array(n).fill(type); // all the same kind
  return Array.from({ length: n }, (_, i) => ((askedSoFar + i) % 2 === 0 ? "technical" : "behavioural")); // or one after the other
} // end of nextKinds function

/** Four questions per session: technical, behavioural, or two of each (alternating). */
export function pickQuestions(role: string, type: string, opts: PickOptions = {}): PracticeQuestion[] { // choose four questions
  const pool = candidateQuestions(role, !!opts.matches); // all possible questions
  const technical = pool.filter((q) => q.kind === "technical"); // the technical ones
  const behavioural = pool.filter((q) => q.kind === "behavioural"); // the behavioural ones
  if (type === "technical") return best(technical, QUESTIONS_PER_SESSION, opts); // four technical ones
  if (type === "behavioural") return best(behavioural, QUESTIONS_PER_SESSION, opts); // four behavioural ones
  const t = best(technical, 2, opts); // the two best technical ones
  const b = best(behavioural, 2, opts); // the two best behavioural ones
  return [t[0], b[0], t[1], b[1]]; // one after the other
} // end of pickQuestions function
