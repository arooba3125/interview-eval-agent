import { useEffect, useRef, useState } from "react"; // load useEffect, useRef, useState from React, the screen-building library
import { Link, useNavigate, useParams } from "react-router-dom"; // load Link, useNavigate, useParams from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { useInterviewSession } from "../../viewmodels/useInterviewSession"; // load useInterviewSession from our own "useInterviewSession" file
import { useMediaRecorder } from "../../viewmodels/useMediaRecorder"; // load useMediaRecorder from our own "useMediaRecorder" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, MAX_ANSWER_SECONDS, labelFor } from "../../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, MAX_ANSWER_SECONDS, labelFor from our own "options" file
import { interviewerNote } from "../../domain/interviewers"; // load interviewerNote from our own "interviewers" file
import QuestionCard from "../components/QuestionCard"; // load QuestionCard from our own "QuestionCard" file
import QuestionProgress from "../components/QuestionProgress"; // load QuestionProgress from our own "QuestionProgress" file
import CameraPreview from "../components/CameraPreview"; // load CameraPreview from our own "CameraPreview" file
import RecordingControls from "../components/RecordingControls"; // load RecordingControls from our own "RecordingControls" file
import AnalysisQueue from "../components/AnalysisQueue"; // load AnalysisQueue from our own "AnalysisQueue" file
import StatusMessage from "../components/StatusMessage"; // load StatusMessage from our own "StatusMessage" file
import StepIndicator from "../components/StepIndicator"; // load StepIndicator from our own "StepIndicator" file
import PermissionHelp from "../components/PermissionHelp"; // load PermissionHelp from our own "PermissionHelp" file
import GazeObservation from "../components/GazeObservation"; // load GazeObservation from our own "GazeObservation" file
import { useGazeObservation } from "../../viewmodels/useGazeObservation"; // load useGazeObservation from our own "useGazeObservation" file
import { useAnswerJobs } from "../../viewmodels/useAnswerJobs"; // load useAnswerJobs from our own "useAnswerJobs" file

// Step 3: show a question, record, submit, next question. Answers are analysed in the background
// and every result is shown in the report at the end.
export default function InterviewPage() { // the page where the interview happens
  const { sessionId = "" } = useParams(); // the id from the address
  const headingRef = usePageTitle("Interview"); // the title of the page
  const navigate = useNavigate(); // lets us change the page
  const vm = useInterviewSession(sessionId); // the questions and steps
  const analysis = useAnswerJobs(sessionId); // the analysis in the background
  const cameraOn = vm.record?.camera_enabled ?? false; // is the camera on?
  const media = useMediaRecorder({ video: cameraOn, maxSeconds: MAX_ANSWER_SECONDS }); // the recorder with its time limit
  // Approximate gaze observation: only with the camera on AND the candidate's opt-in to camera cues.
  const gaze = useGazeObservation({ // follows the eye direction
    cameraOn, // only with the camera
    consent: vm.record?.session.consent_video_analysis ?? false, // only if the user agreed
    stream: media.stream, // the camera picture
    cameraError: media.status === "error", // did the camera fail?
    recording: media.status === "recording", // only while recording
  }); // end of gaze
  const [confirmEnd, setConfirmEnd] = useState(false); // was "End interview" pressed once?
  const questionRef = useRef<HTMLDivElement>(null); // a link to the question

  // Open the mic/camera once so the preview is live before recording.
  useEffect(() => { // run this code after the screen updates
    if (vm.record) void media.open(); // turn on microphone and camera
  }, [vm.record?.session.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { // run this code after the screen updates
    if (vm.phase === "answering" && vm.justSaved) questionRef.current?.focus(); // go to the new question, for keyboard users
    if (vm.phase === "done") { // is the interview over?
      media.release(); // turn off microphone and camera
      navigate(`/interview/${sessionId}/summary`, { replace: true }); // open the report
    } // end of this if check
  }, [vm.phase]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!vm.record) { // was the session not found?
    return ( // return what to show on screen
      <div className="narrow stack-lg">{/* a narrow page */}
        <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
          Interview not found{/* the heading text */}
        </h1>{/* end of this h1 element */}
        <StatusMessage // show a message box
          variant="empty" // in the empty style
          title="We could not find this practice session" // the title of the message
          actions={ // buttons shown with the message
            <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
              Start a new interview{/* the link text */}
            </Link> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          It may have been started in another browser or removed from this device.{/* the possible reason */}
        </StatusMessage>{/* end of this StatusMessage element */}
      </div> // end of the "narrow" part
    ); // end of the returned result
  } // end of this if check

  const s = vm.record.session; // short name for the session

  async function submit() { // send the answer
    if (!media.recording) return; // stop without a recording
    await vm.submit(media.recording.blob, media.recording.durationS, media.discard); // send it, then delete the recording
  } // end of submit function

  function endInterview() { // end the interview
    media.release(); // turn off microphone and camera
    vm.finishEarly(); // mark it as finished
    navigate(`/interview/${sessionId}/summary`); // open the report
  } // end of endInterview function

  const showQuestion = vm.question && (vm.phase === "answering" || vm.phase === "saving"); // should the question be shown?

  return ( // return what to show on screen
    <div className="stack-lg">{/* the page */}
      <StepIndicator current={2} />{/* step 3 of 4 */}
      <div className="room-head">{/* the top of the page */}
        <div>{/* a box to group content */}
          <h1 ref={headingRef} tabIndex={-1} className="h2">{/* the heading */}
            {s.job_role} interview{/* for example "Data Scientist interview" */}
          </h1>{/* end of the "h2" part */}
          <p className="muted small">{/* the line with details */}
            {labelFor(EXPERIENCE_LEVELS, s.experience_level)} · {labelFor(INTERVIEW_TYPES, s.interview_type)} ·{" "}{/* level and kind of interview */}
            {cameraOn ? "Camera and microphone" : "Microphone only"}{/* the devices in use */}
            {s.question_source === "profile" && " · Questions matched to your text"}{/* are the questions matched to the CV? */}
            {s.question_source === "gemini" && " · Questions written by Gemini"}{/* are they written by Gemini? */}
            {interviewerNote(s.interviewer)}{/* the interviewer style */}
          </p>{/* end of the "muted" part */}
          {s.question_note && <p className="source-note">{s.question_note}</p>}{/* a note about the questions */}
        </div>{/* end of this div element */}
        {vm.question && <QuestionProgress current={vm.question.index} total={vm.question.total} answered={vm.answeredCount} />}{/* shows how far the interview is */}
        <div className="room-head__end">{/* the right side */}
          {confirmEnd ? ( // was "End interview" pressed?
            <div className="confirm" role="group" aria-label="Confirm ending the interview">{/* ask again to be sure */}
              <span className="small">End the interview and see your report?</span>{/* the question to the user */}
              <button type="button" className="btn btn--danger btn--sm" onClick={endInterview}>{/* the button that ends it */}
                End{/* the button text */}
              </button>{/* end of the "btn" part */}
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setConfirmEnd(false)} autoFocus>{/* the button that goes back */}
                Cancel{/* the button text */}
              </button>{/* end of the "btn" part */}
            </div> // end of the "confirm" part
          ) : ( // otherwise show this
            <button // a button
              type="button" // a normal button that does not submit a form
              className="btn btn--secondary btn--sm" // the look of the button
              onClick={() => setConfirmEnd(true)} // ask if the user is sure
              disabled={media.status === "recording" || vm.phase === "saving"} // off while recording or saving
            >{/* end of this button element */}
              End interview{/* the button text */}
            </button> // end of this button element
          )}{/* end of this part */}
        </div>{/* end of the "room-head__end" part */}
      </div>{/* end of the "room-head" part */}

      {vm.phase === "loading" && ( // is the next question loading?
        <StatusMessage // show a message box
          variant="loading" // in the loading style
          title={s.question_source === "gemini" ? "Gemini is writing your next question…" : "Loading the next question…"} // the text depends on who writes the questions
        /> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {vm.phase === "considering" && ( // is it waiting for a follow-up?
        <StatusMessage // show a message box
          variant="loading" // in the loading style
          title="The interviewer is thinking about your answer…" // the title of the message
          actions={ // buttons shown with the message
            <button type="button" className="btn btn--secondary" onClick={vm.skipFollowUp}>{/* the button to stop waiting */}
              Skip to the next question{/* the button text */}
            </button> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          Your answer is saved. If there is a follow-up question, it comes next.{/* the explanation */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {vm.phase === "error" && ( // did loading fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          title="The question could not be loaded" // the title of the message
          actions={ // buttons shown with the message
            <button type="button" className="btn btn--primary" onClick={() => void vm.loadNext()}>{/* the button to load again */}
              Try again{/* the button text */}
            </button> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {vm.loadError}{/* the reason */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {showQuestion && vm.question && ( // show the question when it is ready
        <div className="room">{/* the room of the interview */}
          <div className="room__question stack-md">{/* the place for the question */}
            {vm.justSaved && vm.phase === "answering" && ( // was an answer just saved?
              <p className="saved-note" role="status">{/* the line that says so */}
                <span className="saved-note__icon" aria-hidden="true">✓</span>{/* a tick */}
                Answer {vm.justSaved} saved. Results will be in your report.{/* the text */}
              </p> // end of the "saved-note" part
            )}{/* end of this optional part */}
            <div ref={questionRef} tabIndex={-1} className="focus-target">{/* the place the keyboard goes to */}
              <QuestionCard // the card with the question
                question={vm.question} // the question
                recording={media.status === "recording"} // is it recording now?
                interviewer={s.interviewer} // the interviewer style
                isRetry={s.is_retry} // is it a repeated question?
              />{/* end of this QuestionCard element */}
            </div>{/* end of the "focus-target" part */}
          </div>{/* end of the "room__question" part */}

          <div className="room__main stack-md">{/* the main part */}
            {/* While reviewing a video answer, its replay takes the place of the live view. */}
            {cameraOn && media.recording ? null : cameraOn ? ( // hide the live picture while listening again
              <CameraPreview // the camera picture
                stream={media.stream} // the camera
                recording={media.status === "recording"} // is it recording now?
                placeholder={media.status === "error" ? "Camera not available" : "Starting camera…"} // the text without a picture
              /> // end of this CameraPreview element
            ) : ( // otherwise show this
              <div className={`stage${media.status === "recording" ? " stage--recording" : ""}`}>{/* the box without a camera */}
                <span className="stage__orb">{/* a round shape */}
                  <svg viewBox="0 0 24 24" aria-hidden="true">{/* the drawing */}
                    <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z" />{/* the microphone symbol */}
                  </svg>{/* end of this svg element */}
                </span>{/* end of the "stage__orb" part */}
                <p>{media.status === "recording" ? "Listening…" : "Microphone only"}</p>{/* the text below it */}
              </div> // end of this div element
            )}{/* end of this part */}

            {vm.phase === "answering" && ( // can the user answer now?
              <>{/* group of elements without an extra box */}
                {media.status === "error" ? ( // did the microphone fail?
                  <StatusMessage // show a message box
                    variant="error" // in the error style
                    title="We cannot access your microphone" // the title of the message
                    actions={ // buttons shown with the message
                      <button type="button" className="btn btn--primary" onClick={() => void media.open()}>{/* the button to try again */}
                        Try again{/* the button text */}
                      </button> // end of the "btn" part
                    } // end of actions
                  >{/* end of this StatusMessage element */}
                    {media.error}{/* the reason */}
                    <PermissionHelp device="microphone" />{/* help for a blocked microphone */}
                  </StatusMessage> // end of this StatusMessage element
                ) : ( // otherwise show this
                  <RecordingControls // the buttons for recording
                    status={media.status} // the state of the recorder
                    elapsed={media.elapsed} // seconds recorded so far
                    level={media.level} // how loud it is
                    maxSeconds={MAX_ANSWER_SECONDS} // the time limit
                    recording={media.recording} // the finished recording
                    hasVideo={cameraOn} // is there a picture too?
                    submitLabel={vm.isLastQuestion ? "Submit and finish" : s.follow_ups ? "Submit answer" : "Submit and next question"} // the text of the send button
                    onRecord={() => void media.start()} // start recording
                    onStop={media.stop} // stop recording
                    onDiscard={media.discard} // delete the recording
                    onSubmit={() => void submit()} // send the answer
                  /> // end of this RecordingControls element
                )}{/* end of this part */}
                {vm.submitError && ( // did sending fail?
                  <StatusMessage // show a message box
                    variant="error" // in the error style
                    title="Your answer could not be saved" // the title of the message
                    actions={ // buttons shown with the message
                      media.recording && ( // only if there is a recording
                        <button type="button" className="btn btn--primary" onClick={() => void submit()}>{/* the button to send again */}
                          Retry submission{/* the button text */}
                        </button> // end of the "btn" part
                      ) // end of this part
                    } // end of actions
                  >{/* end of this StatusMessage element */}
                    {vm.submitError}{/* the reason */}
                  </StatusMessage> // end of this StatusMessage element
                )}{/* end of this optional part */}
              </> // end of the group of elements
            )}{/* end of this optional part */}

            {vm.phase === "saving" && <StatusMessage variant="loading" title="Saving your answer…" />}{/* show that it is being saved */}
          </div>{/* end of the "room__main" part */}

          <aside className="room__side stack-md" aria-label="Analysis">{/* the side part */}
            <AnalysisQueue results={analysis.results} jobFor={analysis.jobFor} />{/* shows how far the analysis is */}
            {cameraOn && s.consent_video_analysis && <GazeObservation state={gaze} onRetry={gaze.retry} cameraError={media.error} />}{/* the eye direction, if the user agreed */}
          </aside>{/* end of the "room__side" part */}
        </div> // end of the "room" part
      )}{/* end of this optional part */}
    </div> // end of the "stack-lg" part
  ); // end of the returned result
} // end of InterviewPage function
