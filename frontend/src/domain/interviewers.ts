import type { Option } from "./options";
import type { Interviewer, Question } from "./types";

// Interviewer styles. A style changes how questions are asked: the lines before a question, the speed of
// the voice, and the wording of questions and follow-ups. It never changes how answers are scored.

export const INTERVIEWERS: Option<Interviewer>[] = [
  { value: "balanced", label: "Balanced", description: "Neutral and professional" },
  { value: "friendly", label: "Friendly", description: "Warm and patient, puts you at ease" },
  { value: "strict", label: "Strict", description: "Direct, and presses vague answers" },
  { value: "expert", label: "Expert", description: "Wants details, reasons and trade-offs" },
];

interface Manner {
  /** Speech rate, 1 = the voice's normal speed. */
  rate: number;
  opening: string;
  /** Said before later questions, in turn. The interviewer has not judged the answer, so no praise. */
  next: string[];
  followUp: string[];
}

const MANNERS: Record<Exclude<Interviewer, "balanced">, Manner> = {
  friendly: {
    rate: 0.95,
    opening: "Hi, thanks for coming in. Take your time, there is no rush.",
    next: ["Thank you for sharing that. Here's another one.", "Thanks. Whenever you're ready.", "Thank you. Let's talk about something else."],
    followUp: ["Thanks, I'd like to hear a little more.", "Thank you. Can we stay on that for a moment?"],
  },
  strict: {
    rate: 1.08,
    opening: "Let's get started. Keep your answers specific.",
    next: ["Next question.", "Moving on.", "All right. Next."],
    followUp: ["Let me press you on that.", "Stay on that for a moment."],
  },
  expert: {
    rate: 1,
    opening: "Hello. I'll be looking at how you think, so explain your reasoning as you go.",
    next: ["Let's look at another area.", "Let's move to a different topic.", "Now for something different."],
    followUp: ["Let's dig into that.", "I'd like to look at that more closely."],
  },
};

const mannerOf = (i: Interviewer | undefined) => (i && i !== "balanced" ? MANNERS[i] : undefined);

/** What the interviewer says before a question, or null (balanced, and repeats of a single question). */
export function leadIn(interviewer: Interviewer | undefined, question: Question, isRetry = false): string | null {
  const m = mannerOf(interviewer);
  if (!m || isRetry) return null;
  if (question.follow_up_to) return m.followUp[question.index % m.followUp.length];
  return question.index === 1 ? m.opening : m.next[question.index % m.next.length];
}

export const speechRate = (interviewer: Interviewer | undefined): number => mannerOf(interviewer)?.rate ?? 1;

/** " · Strict interviewer" for session headings; empty for the default and for older sessions. */
export function interviewerNote(interviewer: Interviewer | undefined): string {
  const label = interviewer !== "balanced" && INTERVIEWERS.find((o) => o.value === interviewer)?.label;
  return label ? ` · ${label} interviewer` : "";
}
