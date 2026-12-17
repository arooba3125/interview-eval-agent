import { useState, type ChangeEvent, type FormEvent } from "react"; // load useState, ChangeEvent, FormEvent from React, the screen-building library
import { useNavigate, useSearchParams } from "react-router-dom"; // load useNavigate, useSearchParams from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { OTHER_ROLE, PROFILE_MAX, useInterviewSetup } from "../../viewmodels/useInterviewSetup"; // load OTHER_ROLE, PROFILE_MAX, useInterviewSetup from our own "useInterviewSetup" file
import { extractProfileText } from "../../services/questionGenApi"; // load extractProfileText from our own "questionGenApi" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES } from "../../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, JOB_ROLES from our own "options" file
import { INTERVIEWERS } from "../../domain/interviewers"; // load INTERVIEWERS from our own "interviewers" file
import OptionCards from "../components/OptionCards"; // load OptionCards from our own "OptionCards" file
import StepIndicator from "../components/StepIndicator"; // load StepIndicator from our own "StepIndicator" file

const PROFILE_PLACEHOLDER = [ // the example text in the CV field
  "For example:", // first line
  "- Built REST APIs with FastAPI and PostgreSQL", // second line
  "- Set up CI pipelines and Docker deployments", // third line
].join("\n"); // join them with line breaks

// Step 1: choose role, level and interview type. Consent is asked on the next step.
export default function SetupPage() { // the page to choose the interview
  const headingRef = usePageTitle("Set up your interview"); // the title of the page
  const navigate = useNavigate(); // lets us change the page
  const [params] = useSearchParams(); // the values in the address
  const vm = useInterviewSetup(params.get("type")); // the data and functions of this page
  const [fileError, setFileError] = useState<string | null>(null); // the error text for the file
  const [fileNote, setFileNote] = useState<string | null>(null); // the note about the file
  const [reading, setReading] = useState(false); // is a file being read?

  /** Text files are read here; PDF and Word files are read by the local backend (not stored). */
  async function onFile(e: ChangeEvent<HTMLInputElement>) { // when a file is chosen
    const file = e.target.files?.[0]; // the file
    e.target.value = ""; // allow the same file again later
    if (!file) return; // stop if there is none
    setFileError(null); // remove the old error
    setFileNote(null); // remove the old note
    if (/\.doc$/i.test(file.name)) { // is it an old Word file?
      setFileError("Old Word files (.doc) are not supported. Save the CV as .docx or PDF and upload it again."); // say that it can not be used
      return; // stop here
    } // end of this if check
    if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) { // is it another kind of file?
      setFileError("Upload a PDF, Word (.docx) or text file."); // say which kinds are allowed
      return; // stop here
    } // end of this if check
    if (file.size > 10 * 1024 * 1024) { // is it larger than 10 MB (megabytes)?
      setFileError("This file is larger than 10 MB. Upload a smaller file or paste the text."); // say so
      return; // stop here
    } // end of this if check
    setReading(true); // show that it is being read
    try { // try the steps below and catch any error
      if (/\.(txt|md)$/i.test(file.name)) { // is it a simple text file?
        vm.setProfile((await file.text()).slice(0, PROFILE_MAX)); // read it here, up to the limit
      } else { // otherwise
        const result = await extractProfileText(file); // otherwise the server reads it
        vm.setProfile(result.text); // put the text in the field
        setFileNote( // show a note
          `Read ${result.words} words from ${file.name}${result.truncated ? " (shortened to fit)" : ""}. Check the text below and edit it if anything is wrong.`, // with the number of words
        ); // end of the setFileNote call
      } // end of the else part
    } catch (err) { // something went wrong
      setFileError(err instanceof Error ? err.message : "The file could not be read."); // show the error
    } finally { // always do this at the end
      setReading(false); // reading is over
    } // end of the clean-up part
  } // end of onFile function

  function onSubmit(e: FormEvent) { // when the form is sent
    e.preventDefault(); // do not reload the page
    if (vm.submit()) navigate("/setup/devices"); // go on if everything is right
    else document.getElementById("setup-errors")?.focus(); // otherwise go to the list of problems
  } // end of onSubmit function

  const errorLinks: { id: string; msg?: string }[] = [ // the problems with links to their fields
    { id: "job-role", msg: vm.errors.role }, // the job role
    { id: "custom-role", msg: vm.errors.customRole }, // the typed role
    { id: "level-intern", msg: vm.errors.level }, // the level
    { id: "type-technical", msg: vm.errors.type }, // the kind of interview
    { id: "profile", msg: vm.errors.profile }, // the CV text
  ]; // end of errorLinks

  return ( // return what to show on screen
    <div className="narrow stack-lg">{/* a narrow page */}
      <StepIndicator current={0} />{/* step 1 of 4 */}
      <div>{/* a box to group content */}
        <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
          Set up your interview{/* the heading text */}
        </h1>{/* end of this h1 element */}
        <p className="lead">Choose the role and type of interview to practise. Add your CV or a job description to get questions that fit it.</p>{/* a short introduction */}
      </div>{/* end of this div element */}

      {vm.submitted && vm.errorCount > 0 && ( // are there problems after sending?
        <div className="error-summary" id="setup-errors" tabIndex={-1} role="alert" aria-labelledby="setup-errors-title">{/* the list of problems */}
          <p id="setup-errors-title" className="error-summary__title">{/* its title */}
            Please fix {vm.errorCount === 1 ? "1 problem" : `${vm.errorCount} problems`} to continue{/* with the number of problems */}
          </p>{/* end of the "error-summary__title" part */}
          <ul>{/* start a bullet list */}
            {errorLinks // go through the problems
              .filter((l) => l.msg) // only real ones
              .map((l) => ( // turn each into a link
                <li key={l.id}>{/* one problem */}
                  <a href={`#${l.id}`} onClick={(e) => (e.preventDefault(), document.getElementById(l.id)?.focus())}>{/* the link jumps to the field */}
                    {l.msg}{/* the error text */}
                  </a>{/* end of this a element */}
                </li> // end of this li element
              ))}{/* end of this list */}
          </ul>{/* end of this ul element */}
        </div> // end of the "error-summary" part
      )}{/* end of this optional part */}

      <form className="card form stack-lg" onSubmit={onSubmit} noValidate>{/* the form */}
        <div className={`field${vm.errors.role ? " field--invalid" : ""}`}>{/* the field for the role, red if wrong */}
          <label className="field__label" htmlFor="job-role">{/* the name of the field */}
            Job role <span className="required" aria-hidden="true">*</span>{/* with a star, because it is needed */}
          </label>{/* end of the "field__label" part */}
          <select // the list to choose from
            id="job-role" // its id
            className="input" // its look
            value={vm.role} // the chosen role
            onChange={(e) => vm.setRole(e.target.value)} // remember the choice
            aria-invalid={!!vm.errors.role} // tell screen readers about an error
            aria-describedby={vm.errors.role ? "job-role-error" : undefined} // and where its text is
            required // it must be filled in
          >{/* end of this select element */}
            <option value="">Select a role</option>{/* the empty first choice */}
            {JOB_ROLES.map((r) => ( // go through the roles
              <option key={r} value={r}>{/* one role */}
                {r}{/* its name */}
              </option> // end of this option element
            ))}{/* end of this list */}
            <option value={OTHER_ROLE}>Other (type your own)</option>{/* the choice for another role */}
          </select>{/* end of this select element */}
          {vm.errors.role && ( // is there an error?
            <p className="field__error" id="job-role-error">{/* the line for the error */}
              {vm.errors.role}{/* the error text */}
            </p> // end of the "field__error" part
          )}{/* end of this optional part */}
        </div>{/* end of this div element */}

        {vm.role === OTHER_ROLE && ( // does the user want to type a role?
          <div className={`field${vm.errors.customRole ? " field--invalid" : ""}`}>{/* the field for it, red if wrong */}
            <label className="field__label" htmlFor="custom-role">{/* the name of the field */}
              Your job role <span className="required" aria-hidden="true">*</span>{/* with a star, because it is needed */}
            </label>{/* end of the "field__label" part */}
            <p className="field__hint" id="custom-role-hint">{/* a help text */}
              Custom roles use the general software question set. With a CV or job description below, questions are chosen from every role's set.{/* which questions are used */}
            </p>{/* end of the "field__hint" part */}
            <input // an input field
              id="custom-role" // its id
              className="input" // its look
              type="text" // a simple text field
              value={vm.customRole} // the text now
              onChange={(e) => vm.setCustomRole(e.target.value)} // remember what was typed
              maxLength={80} // the longest text allowed
              autoComplete="organization-title" // lets the browser suggest a job title
              aria-invalid={!!vm.errors.customRole} // tell screen readers about an error
              aria-describedby={`custom-role-hint${vm.errors.customRole ? " custom-role-error" : ""}`} // its help texts
              required // it must be filled in
            />{/* end of this input element */}
            {vm.errors.customRole && ( // is there an error?
              <p className="field__error" id="custom-role-error">{/* the line for the error */}
                {vm.errors.customRole}{/* the error text */}
              </p> // end of the "field__error" part
            )}{/* end of this optional part */}
          </div> // end of this div element
        )}{/* end of this optional part */}

        <OptionCards // the cards for the level
          name="level" // the name of the group
          legend="Experience level" // its heading
          options={EXPERIENCE_LEVELS} // the choices
          value={vm.level} // the chosen level
          onChange={vm.setLevel} // remember the choice
          error={vm.errors.level} // its error
        />{/* end of this OptionCards element */}

        <OptionCards // the cards for the kind of interview
          name="type" // the name of the group
          legend="Interview type" // its heading
          options={INTERVIEW_TYPES} // the choices
          value={vm.type} // the chosen kind
          onChange={vm.setType} // remember the choice
          error={vm.errors.type} // its error
        />{/* end of this OptionCards element */}

        {vm.followUpsSupported && ( // can the styles be used?
          <div>{/* a box to group content */}
            <OptionCards // the cards for the interviewer
              name="interviewer" // the name of the group
              legend="Interviewer" // its heading
              options={INTERVIEWERS} // the choices
              value={vm.interviewer} // the chosen style
              onChange={vm.setInterviewer} // remember the choice
            />{/* end of this OptionCards element */}
            <p className="field__hint">Changes how you are asked, not how your answers are scored.</p>{/* the style does not change the scores */}
          </div> // end of this div element
        )}{/* end of this optional part */}

        <div className={`field${vm.errors.profile ? " field--invalid" : ""}`}>{/* the field for the CV, red if wrong */}
          <label className="field__label" htmlFor="profile">{/* the name of the field */}
            Your CV or the job description <span className="optional-tag">Optional</span>{/* with the label "Optional" */}
          </label>{/* end of the "field__label" part */}
          <p className="field__hint" id="profile-hint">{/* a help text */}
            Upload your CV (PDF, Word or text) or paste it, the job advert, or both. Questions are then based on
            what it mentions. The text is not saved with your results.{/* end of the help text */}
          </p>{/* end of the "field__hint" part */}
          <textarea // a large text field
            id="profile" // its id
            className="input input--textarea input--profile" // its look
            value={vm.profile} // the text now
            onChange={(e) => vm.setProfile(e.target.value)} // remember what was typed
            maxLength={PROFILE_MAX} // the longest text allowed
            placeholder={PROFILE_PLACEHOLDER} // the example text
            aria-invalid={!!vm.errors.profile} // tell screen readers about an error
            aria-describedby={`profile-hint profile-count${vm.errors.profile ? " profile-error" : ""}${fileError ? " profile-file-error" : ""}`} // its help texts
          />{/* end of this textarea element */}
          <div className="profile-tools">{/* the row below the field */}
            <label className={`btn btn--secondary btn--sm file-btn${reading ? " is-busy" : ""}`}>{/* the button for a file */}
              {reading ? "Reading the file…" : "Upload CV (PDF, Word or text)"}{/* its text */}
              <input // an input field
                type="file" // a file field
                accept=".pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain" // the kinds of files allowed
                onChange={onFile} // runs when a file is chosen
                disabled={reading} // off while reading
                className="visually-hidden" // hidden; the button above is shown
              />{/* end of this input element */}
            </label>{/* end of this label element */}
            {vm.profile && ( // is there a text?
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => vm.setProfile("")}>{/* the button to delete it */}
                Clear{/* the button text */}
              </button> // end of the "btn" part
            )}{/* end of this optional part */}
            <span className="muted small" id="profile-count">{/* the counter */}
              {vm.profile.trim() ? `${vm.profile.trim().split(/\s+/).length} words` : "No text: questions come from the role's set"}{/* the number of words */}
            </span>{/* end of the "muted" part */}
          </div>{/* end of the "profile-tools" part */}
          {fileNote && ( // is there a note about the file?
            <p className="field__note" role="status">{/* the line for it */}
              {fileNote}{/* the note */}
            </p> // end of the "field__note" part
          )}{/* end of this optional part */}
          {fileError && ( // was there a problem with the file?
            <p className="field__error" id="profile-file-error" role="alert">{/* the line for it */}
              {fileError}{/* the error text */}
            </p> // end of the "field__error" part
          )}{/* end of this optional part */}
          {vm.errors.profile && ( // is there an error in the text?
            <p className="field__error" id="profile-error">{/* the line for it */}
              {vm.errors.profile}{/* the error text */}
            </p> // end of the "field__error" part
          )}{/* end of this optional part */}
        </div>{/* end of this div element */}

        <fieldset className="field gen-choice">{/* the group "who writes the questions" */}
          <legend className="field__label">Who writes the questions</legend>{/* its heading */}
          {vm.generator?.available ? ( // can Gemini be used?
            <>{/* group of elements without an extra box */}
              <label className="check">{/* the choice */}
                <input type="checkbox" checked={vm.useGemini} onChange={(e) => vm.setUseGemini(e.target.checked)} />{/* the tick box */}
                <span>{/* its text */}
                  <strong>Gemini writes new questions for my role{vm.profile.trim() ? " and CV" : ""}</strong>{/* the main text */}
                  <span className="check__desc">{/* the explanation */}
                    Your role, experience level and CV text are sent to Google&apos;s Gemini API. Your recordings
                    are not: they are analysed on this computer. Turn this off to use the built-in questions.{/* end of the explanation */}
                  </span>{/* end of the "check__desc" part */}
                </span>{/* end of this span element */}
              </label>{/* end of the "check" part */}
            </> // end of the group of elements
          ) : ( // otherwise show this
            <p className="field__hint">{/* a help text without Gemini */}
              Built-in questions{vm.profile.trim() ? ", matched to your CV" : ""}. The interview continues until you
              end it.{" "}{/* end of the sentence */}
              {vm.generator ? "To have Gemini write questions, add GEMINI_API_KEY to backend/.env and restart the backend." : ""}{/* how to turn Gemini on */}
            </p> // end of the "field__hint" part
          )}{/* end of this part */}
        </fieldset>{/* end of the "field" part */}

        {vm.followUpsSupported && ( // are follow-ups possible?
          <fieldset className="field gen-choice">{/* the group for follow-ups */}
            <legend className="field__label">Follow-up questions</legend>{/* its heading */}
            <label className="check">{/* the first choice */}
              <input type="checkbox" checked={vm.followUps} onChange={(e) => vm.setFollowUps(e.target.checked)} />{/* the tick box */}
              <span>{/* its text */}
                <strong>Ask me follow-up questions</strong>{/* the main text */}
                <span className="check__desc">{/* the explanation */}
                  The interviewer takes about 5 to 15 seconds after an answer to think of one. You can skip the wait.{/* how long it takes */}
                </span>{/* end of the "check__desc" part */}
              </span>{/* end of this span element */}
            </label>{/* end of the "check" part */}
            {vm.followUps && vm.generator?.available && ( // are follow-ups and Gemini both possible?
              <label className="check gen-choice__sub">{/* the second choice */}
                <input // an input field
                  type="checkbox" // a tick box
                  checked={vm.geminiFollowUps} // is it ticked?
                  onChange={(e) => vm.setGeminiFollowUps(e.target.checked)} // remember the choice
                />{/* end of this input element */}
                <span>{/* its text */}
                  <strong>Let Gemini write them from what I say</strong>{/* the main text */}
                  <span className="check__desc">{/* the explanation */}
                    More specific questions, but the text of each answer is sent to Google. Your recordings are not.
                    When this is off, follow-ups are made on this computer.{/* end of the explanation */}
                  </span>{/* end of the "check__desc" part */}
                </span>{/* end of this span element */}
              </label> // end of the "check" part
            )}{/* end of this optional part */}
          </fieldset> // end of the "field" part
        )}{/* end of this optional part */}

        <div className="btn-row">{/* the row of buttons */}
          <button type="submit" className="btn btn--primary btn--lg">{/* the button that sends the form */}
            Continue to device check{/* the button text */}
          </button>{/* end of the "btn" part */}
        </div>{/* end of the "btn-row" part */}
      </form>{/* end of the "card" part */}
    </div> // end of the "narrow" part
  ); // end of the returned result
} // end of SetupPage function
