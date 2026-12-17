import type { ExperienceLevel, InterviewType } from "./types"; // load the types ExperienceLevel, InterviewType from our own "types" file

export interface Option<T extends string> { // one choice in a list; T is the allowed value type
  value: T; // the value used in the code
  label: string; // the name shown to the user
  description: string; // a short explanation
} // end of Option

export const JOB_ROLES = [ // the job roles the user can pick
  "Software Engineer", // a role
  "Frontend Developer", // a role
  "Backend Developer", // a role
  "Data Scientist", // a role
  "Machine Learning Engineer", // a role
  "Product Manager", // a role
] as const; // the list can not be changed

export const EXPERIENCE_LEVELS: Option<ExperienceLevel>[] = [ // the experience levels
  { value: "intern", label: "Intern", description: "Student or first internship" }, // the lowest level
  { value: "junior", label: "Junior", description: "0 to 2 years" }, // the next level
  { value: "mid", label: "Mid-level", description: "2 to 5 years" }, // the middle level
  { value: "senior", label: "Senior", description: "5+ years" }, // the highest level
]; // end of EXPERIENCE_LEVELS

export const INTERVIEW_TYPES: Option<InterviewType>[] = [ // the kinds of interview
  { value: "technical", label: "Technical", description: "Concepts, design and problem solving" }, // questions about knowledge
  { value: "behavioural", label: "Behavioural", description: "Past experience, teamwork and decisions" }, // questions about past experience
  { value: "mixed", label: "Mixed", description: "A blend of technical and behavioural" }, // both kinds together
]; // end of INTERVIEW_TYPES

export const labelFor = <T extends string>(options: Option<T>[], value: string): string => // find the shown name of a value
  options.find((o) => o.value === value)?.label ?? value; // use the name, or the value itself if it is unknown

/** Longest answer the recorder accepts, in seconds. */
export const MAX_ANSWER_SECONDS = 180; // the limit: 180 seconds, which is 3 minutes
