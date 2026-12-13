import { useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { OTHER_ROLE, PROFILE_MAX, useInterviewSetup } from "../../viewmodels/useInterviewSetup";
import { extractProfileText } from "../../services/questionGenApi";
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES } from "../../domain/options";
import { INTERVIEWERS } from "../../domain/interviewers";
import OptionCards from "../components/OptionCards";
import StepIndicator from "../components/StepIndicator";

const PROFILE_PLACEHOLDER = [
  "For example:",
  "- Built REST APIs with FastAPI and PostgreSQL",
  "- Set up CI pipelines and Docker deployments",
].join("\n");

// Step 1: choose role, level and interview type. Consent is asked on the next step.
export default function SetupPage() {
  const headingRef = usePageTitle("Set up your interview");
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const vm = useInterviewSetup(params.get("type"));
  const [fileError, setFileError] = useState<string | null>(null);
  const [fileNote, setFileNote] = useState<string | null>(null);
  const [reading, setReading] = useState(false);

  /** Text files are read here; PDF and Word files are read by the local backend (not stored). */
  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setFileError(null);
    setFileNote(null);
    if (/\.doc$/i.test(file.name)) {
      setFileError("Old Word files (.doc) are not supported. Save the CV as .docx or PDF and upload it again.");
      return;
    }
    if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) {
      setFileError("Upload a PDF, Word (.docx) or text file.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setFileError("This file is larger than 10 MB. Upload a smaller file or paste the text.");
      return;
    }
    setReading(true);
    try {
      if (/\.(txt|md)$/i.test(file.name)) {
        vm.setProfile((await file.text()).slice(0, PROFILE_MAX));
      } else {
        const result = await extractProfileText(file);
        vm.setProfile(result.text);
        setFileNote(
          `Read ${result.words} words from ${file.name}${result.truncated ? " (shortened to fit)" : ""}. Check the text below and edit it if anything is wrong.`,
        );
      }
    } catch (err) {
      setFileError(err instanceof Error ? err.message : "The file could not be read.");
    } finally {
      setReading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (vm.submit()) navigate("/setup/devices");
    else document.getElementById("setup-errors")?.focus();
  }

  const errorLinks: { id: string; msg?: string }[] = [
    { id: "job-role", msg: vm.errors.role },
    { id: "custom-role", msg: vm.errors.customRole },
    { id: "level-intern", msg: vm.errors.level },
    { id: "type-technical", msg: vm.errors.type },
    { id: "profile", msg: vm.errors.profile },
  ];

  return (
    <div className="narrow stack-lg">
      <StepIndicator current={0} />
      <div>
        <h1 ref={headingRef} tabIndex={-1}>
          Set up your interview
        </h1>
        <p className="lead">Choose the role and type of interview to practise. Add your CV or a job description to get questions that fit it.</p>
      </div>

      {vm.submitted && vm.errorCount > 0 && (
        <div className="error-summary" id="setup-errors" tabIndex={-1} role="alert" aria-labelledby="setup-errors-title">
          <p id="setup-errors-title" className="error-summary__title">
            Please fix {vm.errorCount === 1 ? "1 problem" : `${vm.errorCount} problems`} to continue
          </p>
          <ul>
            {errorLinks
              .filter((l) => l.msg)
              .map((l) => (
                <li key={l.id}>
                  <a href={`#${l.id}`} onClick={(e) => (e.preventDefault(), document.getElementById(l.id)?.focus())}>
                    {l.msg}
                  </a>
                </li>
              ))}
          </ul>
        </div>
      )}

      <form className="card form stack-lg" onSubmit={onSubmit} noValidate>
        <div className={`field${vm.errors.role ? " field--invalid" : ""}`}>
          <label className="field__label" htmlFor="job-role">
            Job role <span className="required" aria-hidden="true">*</span>
          </label>
          <select
            id="job-role"
            className="input"
            value={vm.role}
            onChange={(e) => vm.setRole(e.target.value)}
            aria-invalid={!!vm.errors.role}
            aria-describedby={vm.errors.role ? "job-role-error" : undefined}
            required
          >
            <option value="">Select a role</option>
            {JOB_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
            <option value={OTHER_ROLE}>Other (type your own)</option>
          </select>
          {vm.errors.role && (
            <p className="field__error" id="job-role-error">
              {vm.errors.role}
            </p>
          )}
        </div>

        {vm.role === OTHER_ROLE && (
          <div className={`field${vm.errors.customRole ? " field--invalid" : ""}`}>
            <label className="field__label" htmlFor="custom-role">
              Your job role <span className="required" aria-hidden="true">*</span>
            </label>
            <p className="field__hint" id="custom-role-hint">
              Custom roles use the general software question set. With a CV or job description below, questions are chosen from every role's set.
            </p>
            <input
              id="custom-role"
              className="input"
              type="text"
              value={vm.customRole}
              onChange={(e) => vm.setCustomRole(e.target.value)}
              maxLength={80}
              autoComplete="organization-title"
              aria-invalid={!!vm.errors.customRole}
              aria-describedby={`custom-role-hint${vm.errors.customRole ? " custom-role-error" : ""}`}
              required
            />
            {vm.errors.customRole && (
              <p className="field__error" id="custom-role-error">
                {vm.errors.customRole}
              </p>
            )}
          </div>
        )}

        <OptionCards
          name="level"
          legend="Experience level"
          options={EXPERIENCE_LEVELS}
          value={vm.level}
          onChange={vm.setLevel}
          error={vm.errors.level}
        />

        <OptionCards
          name="type"
          legend="Interview type"
          options={INTERVIEW_TYPES}
          value={vm.type}
          onChange={vm.setType}
          error={vm.errors.type}
        />

        {vm.followUpsSupported && (
          <div>
            <OptionCards
              name="interviewer"
              legend="Interviewer"
              options={INTERVIEWERS}
              value={vm.interviewer}
              onChange={vm.setInterviewer}
            />
            <p className="field__hint">Changes how you are asked, not how your answers are scored.</p>
          </div>
        )}

        <div className={`field${vm.errors.profile ? " field--invalid" : ""}`}>
          <label className="field__label" htmlFor="profile">
            Your CV or the job description <span className="optional-tag">Optional</span>
          </label>
          <p className="field__hint" id="profile-hint">
            Upload your CV (PDF, Word or text) or paste it, the job advert, or both. Questions are then based on
            what it mentions. The text is not saved with your results.
          </p>
          <textarea
            id="profile"
            className="input input--textarea input--profile"
            value={vm.profile}
            onChange={(e) => vm.setProfile(e.target.value)}
            maxLength={PROFILE_MAX}
            placeholder={PROFILE_PLACEHOLDER}
            aria-invalid={!!vm.errors.profile}
            aria-describedby={`profile-hint profile-count${vm.errors.profile ? " profile-error" : ""}${fileError ? " profile-file-error" : ""}`}
          />
          <div className="profile-tools">
            <label className={`btn btn--secondary btn--sm file-btn${reading ? " is-busy" : ""}`}>
              {reading ? "Reading the file…" : "Upload CV (PDF, Word or text)"}
              <input
                type="file"
                accept=".pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
                onChange={onFile}
                disabled={reading}
                className="visually-hidden"
              />
            </label>
            {vm.profile && (
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => vm.setProfile("")}>
                Clear
              </button>
            )}
            <span className="muted small" id="profile-count">
              {vm.profile.trim() ? `${vm.profile.trim().split(/\s+/).length} words` : "No text: questions come from the role's set"}
            </span>
          </div>
          {fileNote && (
            <p className="field__note" role="status">
              {fileNote}
            </p>
          )}
          {fileError && (
            <p className="field__error" id="profile-file-error" role="alert">
              {fileError}
            </p>
          )}
          {vm.errors.profile && (
            <p className="field__error" id="profile-error">
              {vm.errors.profile}
            </p>
          )}
        </div>

        <fieldset className="field gen-choice">
          <legend className="field__label">Who writes the questions</legend>
          {vm.generator?.available ? (
            <>
              <label className="check">
                <input type="checkbox" checked={vm.useGemini} onChange={(e) => vm.setUseGemini(e.target.checked)} />
                <span>
                  <strong>Gemini writes new questions for my role{vm.profile.trim() ? " and CV" : ""}</strong>
                  <span className="check__desc">
                    Your role, experience level and CV text are sent to Google&apos;s Gemini API. Your recordings
                    are not: they are analysed on this computer. Turn this off to use the built-in questions.
                  </span>
                </span>
              </label>
            </>
          ) : (
            <p className="field__hint">
              Built-in questions{vm.profile.trim() ? ", matched to your CV" : ""}. The interview continues until you
              end it.{" "}
              {vm.generator ? "To have Gemini write questions, add GEMINI_API_KEY to backend/.env and restart the backend." : ""}
            </p>
          )}
        </fieldset>

        {vm.followUpsSupported && (
          <fieldset className="field gen-choice">
            <legend className="field__label">Follow-up questions</legend>
            <label className="check">
              <input type="checkbox" checked={vm.followUps} onChange={(e) => vm.setFollowUps(e.target.checked)} />
              <span>
                <strong>Ask me follow-up questions</strong>
                <span className="check__desc">
                  The interviewer takes about 5 to 15 seconds after an answer to think of one. You can skip the wait.
                </span>
              </span>
            </label>
            {vm.followUps && vm.generator?.available && (
              <label className="check gen-choice__sub">
                <input
                  type="checkbox"
                  checked={vm.geminiFollowUps}
                  onChange={(e) => vm.setGeminiFollowUps(e.target.checked)}
                />
                <span>
                  <strong>Let Gemini write them from what I say</strong>
                  <span className="check__desc">
                    More specific questions, but the text of each answer is sent to Google. Your recordings are not.
                    When this is off, follow-ups are made on this computer.
                  </span>
                </span>
              </label>
            )}
          </fieldset>
        )}

        <div className="btn-row">
          <button type="submit" className="btn btn--primary btn--lg">
            Continue to device check
          </button>
        </div>
      </form>
    </div>
  );
}
