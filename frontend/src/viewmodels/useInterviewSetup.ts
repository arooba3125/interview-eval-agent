import { useCallback, useEffect, useState } from "react"; // load useCallback, useEffect, useState from React, the screen-building library
import type { ExperienceLevel, InterviewConfig, Interviewer, InterviewType } from "../domain/types"; // load the types ExperienceLevel, InterviewConfig, Interviewer, InterviewType from our own "types" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES } from "../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES from our own "options" file
import { interviewApi } from "../services/interviewApi"; // load interviewApi from our own "interviewApi" file
import { setupDraft } from "../services/setupDraft"; // load setupDraft from our own "setupDraft" file
import { getGeneratorStatus, type GeneratorStatus } from "../services/questionGenApi"; // load getGeneratorStatus, GeneratorStatus from our own "questionGenApi" file

export const OTHER_ROLE = "__other__"; // marks "other role" in the list

type Field = "role" | "customRole" | "level" | "type" | "profile"; // the fields of the form

export const PROFILE_MIN = 20; // the shortest CV text: 20 letters
export const PROFILE_MAX = 20_000; // the longest CV text: 20,000 letters
export type SetupErrors = Partial<Record<Field, string>>; // an error text for each field

/**
 * ViewModel for the setup form: role, experience level, interview type and an optional CV or job
 * description (used to choose matching questions), with validation.
 */
export function useInterviewSetup(initialType?: string | null) { // everything the setup page needs
  const draft = setupDraft.load(); // choices saved earlier
  const draftIsKnownRole = !!draft && (JOB_ROLES as readonly string[]).includes(draft.job_role); // was the saved role from the list?

  const [role, setRole] = useState<string>(draft ? (draftIsKnownRole ? draft.job_role : OTHER_ROLE) : ""); // the chosen role
  const [customRole, setCustomRole] = useState(draft && !draftIsKnownRole ? draft.job_role : ""); // a role typed by the user
  const [level, setLevel] = useState<ExperienceLevel | "">(draft?.experience_level ?? ""); // the chosen level
  const [type, setType] = useState<InterviewType | "">( // the chosen kind of interview
    INTERVIEW_TYPES.find((o) => o.value === initialType)?.value ?? draft?.interview_type ?? "", // from the link, or saved earlier, or empty
  ); // end of type
  const [profile, setProfile] = useState(draft?.profile_text ?? ""); // the CV text
  const [useGemini, setUseGemini] = useState(draft?.use_gemini ?? true); // should Gemini write the questions?
  const [interviewer, setInterviewer] = useState<Interviewer>(draft?.interviewer ?? "balanced"); // the interviewer style
  const [followUps, setFollowUps] = useState(draft?.follow_ups ?? true); // are follow-ups wanted?
  // Sends the text of answers to Google, so it is never on by default.
  const [geminiFollowUps, setGeminiFollowUps] = useState(draft?.gemini_follow_ups ?? false); // may Gemini write the follow-ups?
  /** Whether the backend can ask Gemini for questions; null while checking or when unreachable. */
  const [generator, setGenerator] = useState<GeneratorStatus | null>(null); // can Gemini be used?

  useEffect(() => { // run this code after the screen updates
    let alive = true; // is the page still open?
    getGeneratorStatus() // ask the server about Gemini
      .then((g) => alive && setGenerator(g)) // remember the answer
      .catch(() => alive && setGenerator(null)); // no answer means it can not be used
    return () => { // when the page is left
      alive = false; // remember that
    }; // end of the returned result
  }, []); // end of this effect; set up only once
  const [errors, setErrors] = useState<SetupErrors>({}); // the errors of the form
  const [submitted, setSubmitted] = useState(false); // was the form sent once?

  const validate = useCallback((): SetupErrors => { // check the form
    const e: SetupErrors = {}; // no errors at first
    if (!role) e.role = "Choose the job role you are practising for."; // a role is needed
    if (role === OTHER_ROLE) { // did the user type a role?
      const r = customRole.trim(); // without extra spaces
      if (r.length < 2) e.customRole = "Enter a job role of at least 2 characters."; // it is too short
      else if (r.length > 60) e.customRole = "Keep the job role under 60 characters."; // it is too long
    } // end of this if check
    if (!level || !EXPERIENCE_LEVELS.some((o) => o.value === level)) e.level = "Choose your experience level."; // a level is needed
    if (!type || !INTERVIEW_TYPES.some((o) => o.value === type)) e.type = "Choose an interview type."; // a kind of interview is needed
    const p = profile.trim(); // the CV text without extra spaces
    if (p && p.length < PROFILE_MIN) e.profile = `Add a little more text (at least ${PROFILE_MIN} characters), or leave it empty.`; // it is too short
    else if (p.length > PROFILE_MAX) e.profile = `Keep the text under ${PROFILE_MAX.toLocaleString()} characters.`; // it is too long
    return e; // give back the errors
  }, [role, customRole, level, type, profile]); // end of validate; re-created or re-run when role, customRole, level, type, profile changes

  /** Returns the config when valid (and saves it for the next step), otherwise null. */
  const submit = useCallback((): InterviewConfig | null => { // send the form
    setSubmitted(true); // remember that it was sent
    const e = validate(); // check it
    setErrors(e); // show the errors
    if (Object.keys(e).length > 0) return null; // stop if there are errors
    const config: InterviewConfig = { // collect all choices
      job_role: role === OTHER_ROLE ? customRole.trim() : role, // the typed role or the chosen one
      experience_level: level as ExperienceLevel, // the level
      interview_type: type as InterviewType, // the kind of interview
      profile_text: profile.trim() || undefined, // the CV text, if there is one
      use_gemini: !!generator?.available && useGemini, // Gemini only if possible and wanted
      interviewer, // the interviewer style
      follow_ups: !!interviewApi.prepareFollowUp && followUps, // follow-ups only if possible and wanted
      gemini_follow_ups: !!generator?.available && followUps && geminiFollowUps, // Gemini follow-ups only if the user agreed
    }; // end of config
    setupDraft.save(config); // save for the next page
    return config; // give back the choices
  }, [validate, role, customRole, level, type, profile, generator, useGemini, followUps, geminiFollowUps, interviewer]); // end of submit; re-created or re-run when validate, role, customRole, level, type, profile, generator, useGemini, followUps, geminiFollowUps, interviewer changes

  // After the first submit, re-validate as the user fixes fields.
  const liveErrors = submitted ? validate() : errors; // after the first try, always show the newest errors

  return { // give back these values
    role, setRole, customRole, setCustomRole, level, setLevel, type, setType, profile, setProfile, // the fields of the form
    useGemini, setUseGemini, generator, // the Gemini choice
    interviewer, setInterviewer, // the interviewer style
    followUps, setFollowUps, geminiFollowUps, setGeminiFollowUps, // the follow-up choices
    followUpsSupported: !!interviewApi.prepareFollowUp, // are follow-ups possible?
    errors: liveErrors, // the errors
    errorCount: Object.keys(liveErrors).length, // how many errors
    submitted, // was it sent?
    submit, // the send function
  }; // end of the returned result
} // end of useInterviewSetup function
