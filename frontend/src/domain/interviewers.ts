import type { Option } from "./options"; // load the type Option from our own "options" file
import type { Interviewer, Question } from "./types"; // load the types Interviewer, Question from our own "types" file

// Interviewer styles. A style changes how questions are asked: the lines before a question, the speed of
// the voice, and the wording of questions and follow-ups. It never changes how answers are scored.

export const INTERVIEWERS: Option<Interviewer>[] = [ // the interviewer styles the user can choose
  { value: "balanced", label: "Balanced", description: "Neutral and professional" }, // the normal style
  { value: "friendly", label: "Friendly", description: "Warm and patient, puts you at ease" }, // the kind style
  { value: "strict", label: "Strict", description: "Direct, and presses vague answers" }, // the hard style
  { value: "expert", label: "Expert", description: "Wants details, reasons and trade-offs" }, // the specialist style
]; // end of INTERVIEWERS

interface Manner { // how one style speaks
  /** Speech rate, 1 = the voice's normal speed. */
  rate: number; // how fast the voice speaks
  opening: string; // what is said before the first question
  /** Said before later questions, in turn. The interviewer has not judged the answer, so no praise. */
  next: string[]; // lines said before the next questions
  followUp: string[]; // lines said before a follow-up question
} // end of Manner

const MANNERS: Record<Exclude<Interviewer, "balanced">, Manner> = { // the lines of each style (balanced has none)
  friendly: { // the friendly style
    rate: 0.95, // speaks a little slower
    opening: "Hi, thanks for coming in. Take your time, there is no rush.", // its first line
    next: ["Thank you for sharing that. Here's another one.", "Thanks. Whenever you're ready.", "Thank you. Let's talk about something else."], // its lines before later questions
    followUp: ["Thanks, I'd like to hear a little more.", "Thank you. Can we stay on that for a moment?"], // its lines before follow-ups
  }, // end of friendly
  strict: { // the strict style
    rate: 1.08, // speaks a little faster
    opening: "Let's get started. Keep your answers specific.", // its first line
    next: ["Next question.", "Moving on.", "All right. Next."], // its lines before later questions
    followUp: ["Let me press you on that.", "Stay on that for a moment."], // its lines before follow-ups
  }, // end of strict
  expert: { // the expert style
    rate: 1, // normal speed
    opening: "Hello. I'll be looking at how you think, so explain your reasoning as you go.", // its first line
    next: ["Let's look at another area.", "Let's move to a different topic.", "Now for something different."], // its lines before later questions
    followUp: ["Let's dig into that.", "I'd like to look at that more closely."], // its lines before follow-ups
  }, // end of expert
}; // end of MANNERS

const mannerOf = (i: Interviewer | undefined) => (i && i !== "balanced" ? MANNERS[i] : undefined); // get the lines of a style, or nothing for balanced

/** What the interviewer says before a question, or null (balanced, and repeats of a single question). */
export function leadIn(interviewer: Interviewer | undefined, question: Question, isRetry = false): string | null { // choose what the interviewer says before a question
  const m = mannerOf(interviewer); // the lines of the chosen style
  if (!m || isRetry) return null; // say nothing for balanced or for a repeated question
  if (question.follow_up_to) return m.followUp[question.index % m.followUp.length]; // for a follow-up, take the next follow-up line
  return question.index === 1 ? m.opening : m.next[question.index % m.next.length]; // first line for question 1, otherwise the next line in turn
} // end of leadIn function

export const speechRate = (interviewer: Interviewer | undefined): number => mannerOf(interviewer)?.rate ?? 1; // the voice speed of a style, normal if not set

/** " · Strict interviewer" for session headings; empty for the default and for older sessions. */
export function interviewerNote(interviewer: Interviewer | undefined): string { // short text about the style for headings
  const label = interviewer !== "balanced" && INTERVIEWERS.find((o) => o.value === interviewer)?.label; // find the name of the style, unless it is balanced
  return label ? ` · ${label} interviewer` : ""; // give the text, or nothing
} // end of interviewerNote function
