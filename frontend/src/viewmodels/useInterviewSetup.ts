import { useCallback, useEffect, useState } from "react";
import type { ExperienceLevel, InterviewConfig, Interviewer, InterviewType } from "../domain/types";
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES } from "../domain/options";
import { interviewApi } from "../services/interviewApi";
import { setupDraft } from "../services/setupDraft";
import { getGeneratorStatus, type GeneratorStatus } from "../services/questionGenApi";

export const OTHER_ROLE = "__other__";

type Field = "role" | "customRole" | "level" | "type" | "profile";

export const PROFILE_MIN = 20;
export const PROFILE_MAX = 20_000;
export type SetupErrors = Partial<Record<Field, string>>;

/**
 * ViewModel for the setup form: role, experience level, interview type and an optional CV or job
 * description (used to choose matching questions), with validation.
 */
export function useInterviewSetup(initialType?: string | null) {
  const draft = setupDraft.load();
  const draftIsKnownRole = !!draft && (JOB_ROLES as readonly string[]).includes(draft.job_role);

  const [role, setRole] = useState<string>(draft ? (draftIsKnownRole ? draft.job_role : OTHER_ROLE) : "");
  const [customRole, setCustomRole] = useState(draft && !draftIsKnownRole ? draft.job_role : "");
  const [level, setLevel] = useState<ExperienceLevel | "">(draft?.experience_level ?? "");
  const [type, setType] = useState<InterviewType | "">(
    INTERVIEW_TYPES.find((o) => o.value === initialType)?.value ?? draft?.interview_type ?? "",
  );
  const [profile, setProfile] = useState(draft?.profile_text ?? "");
  const [useGemini, setUseGemini] = useState(draft?.use_gemini ?? true);
  const [interviewer, setInterviewer] = useState<Interviewer>(draft?.interviewer ?? "balanced");
  const [followUps, setFollowUps] = useState(draft?.follow_ups ?? true);
  // Sends the text of answers to Google, so it is never on by default.
  const [geminiFollowUps, setGeminiFollowUps] = useState(draft?.gemini_follow_ups ?? false);
  /** Whether the backend can ask Gemini for questions; null while checking or when unreachable. */
  const [generator, setGenerator] = useState<GeneratorStatus | null>(null);

  useEffect(() => {
    let alive = true;
    getGeneratorStatus()
      .then((g) => alive && setGenerator(g))
      .catch(() => alive && setGenerator(null));
    return () => {
      alive = false;
    };
  }, []);
  const [errors, setErrors] = useState<SetupErrors>({});
  const [submitted, setSubmitted] = useState(false);

  const validate = useCallback((): SetupErrors => {
    const e: SetupErrors = {};
    if (!role) e.role = "Choose the job role you are practising for.";
    if (role === OTHER_ROLE) {
      const r = customRole.trim();
      if (r.length < 2) e.customRole = "Enter a job role of at least 2 characters.";
      else if (r.length > 60) e.customRole = "Keep the job role under 60 characters.";
    }
    if (!level || !EXPERIENCE_LEVELS.some((o) => o.value === level)) e.level = "Choose your experience level.";
    if (!type || !INTERVIEW_TYPES.some((o) => o.value === type)) e.type = "Choose an interview type.";
    const p = profile.trim();
    if (p && p.length < PROFILE_MIN) e.profile = `Add a little more text (at least ${PROFILE_MIN} characters), or leave it empty.`;
    else if (p.length > PROFILE_MAX) e.profile = `Keep the text under ${PROFILE_MAX.toLocaleString()} characters.`;
    return e;
  }, [role, customRole, level, type, profile]);

  /** Returns the config when valid (and saves it for the next step), otherwise null. */
  const submit = useCallback((): InterviewConfig | null => {
    setSubmitted(true);
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length > 0) return null;
    const config: InterviewConfig = {
      job_role: role === OTHER_ROLE ? customRole.trim() : role,
      experience_level: level as ExperienceLevel,
      interview_type: type as InterviewType,
      profile_text: profile.trim() || undefined,
      use_gemini: !!generator?.available && useGemini,
      interviewer,
      follow_ups: !!interviewApi.prepareFollowUp && followUps,
      gemini_follow_ups: !!generator?.available && followUps && geminiFollowUps,
    };
    setupDraft.save(config);
    return config;
  }, [validate, role, customRole, level, type, profile, generator, useGemini, followUps, geminiFollowUps, interviewer]);

  // After the first submit, re-validate as the user fixes fields.
  const liveErrors = submitted ? validate() : errors;

  return {
    role, setRole, customRole, setCustomRole, level, setLevel, type, setType, profile, setProfile,
    useGemini, setUseGemini, generator,
    interviewer, setInterviewer,
    followUps, setFollowUps, geminiFollowUps, setGeminiFollowUps,
    followUpsSupported: !!interviewApi.prepareFollowUp,
    errors: liveErrors,
    errorCount: Object.keys(liveErrors).length,
    submitted,
    submit,
  };
}
