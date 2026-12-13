import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { useInterviewSession } from "../../viewmodels/useInterviewSession";
import { useMediaRecorder } from "../../viewmodels/useMediaRecorder";
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, MAX_ANSWER_SECONDS, labelFor } from "../../domain/options";
import { interviewerNote } from "../../domain/interviewers";
import QuestionCard from "../components/QuestionCard";
import QuestionProgress from "../components/QuestionProgress";
import CameraPreview from "../components/CameraPreview";
import RecordingControls from "../components/RecordingControls";
import AnalysisQueue from "../components/AnalysisQueue";
import StatusMessage from "../components/StatusMessage";
import StepIndicator from "../components/StepIndicator";
import PermissionHelp from "../components/PermissionHelp";
import GazeObservation from "../components/GazeObservation";
import { useGazeObservation } from "../../viewmodels/useGazeObservation";
import { useAnswerJobs } from "../../viewmodels/useAnswerJobs";

// Step 3: show a question, record, submit, next question. Answers are analysed in the background
// and every result is shown in the report at the end.
export default function InterviewPage() {
  const { sessionId = "" } = useParams();
  const headingRef = usePageTitle("Interview");
  const navigate = useNavigate();
  const vm = useInterviewSession(sessionId);
  const analysis = useAnswerJobs(sessionId);
  const cameraOn = vm.record?.camera_enabled ?? false;
  const media = useMediaRecorder({ video: cameraOn, maxSeconds: MAX_ANSWER_SECONDS });
  // Approximate gaze observation: only with the camera on AND the candidate's opt-in to camera cues.
  const gaze = useGazeObservation({
    cameraOn,
    consent: vm.record?.session.consent_video_analysis ?? false,
    stream: media.stream,
    cameraError: media.status === "error",
    recording: media.status === "recording",
  });
  const [confirmEnd, setConfirmEnd] = useState(false);
  const questionRef = useRef<HTMLDivElement>(null);

  // Open the mic/camera once so the preview is live before recording.
  useEffect(() => {
    if (vm.record) void media.open();
  }, [vm.record?.session.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (vm.phase === "answering" && vm.justSaved) questionRef.current?.focus();
    if (vm.phase === "done") {
      media.release();
      navigate(`/interview/${sessionId}/summary`, { replace: true });
    }
  }, [vm.phase]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!vm.record) {
    return (
      <div className="narrow stack-lg">
        <h1 ref={headingRef} tabIndex={-1}>
          Interview not found
        </h1>
        <StatusMessage
          variant="empty"
          title="We could not find this practice session"
          actions={
            <Link to="/setup" className="btn btn--primary">
              Start a new interview
            </Link>
          }
        >
          It may have been started in another browser or removed from this device.
        </StatusMessage>
      </div>
    );
  }

  const s = vm.record.session;

  async function submit() {
    if (!media.recording) return;
    await vm.submit(media.recording.blob, media.recording.durationS, media.discard);
  }

  function endInterview() {
    media.release();
    vm.finishEarly();
    navigate(`/interview/${sessionId}/summary`);
  }

  const showQuestion = vm.question && (vm.phase === "answering" || vm.phase === "saving");

  return (
    <div className="stack-lg">
      <StepIndicator current={2} />
      <div className="room-head">
        <div>
          <h1 ref={headingRef} tabIndex={-1} className="h2">
            {s.job_role} interview
          </h1>
          <p className="muted small">
            {labelFor(EXPERIENCE_LEVELS, s.experience_level)} · {labelFor(INTERVIEW_TYPES, s.interview_type)} ·{" "}
            {cameraOn ? "Camera and microphone" : "Microphone only"}
            {s.question_source === "profile" && " · Questions matched to your text"}
            {s.question_source === "gemini" && " · Questions written by Gemini"}
            {interviewerNote(s.interviewer)}
          </p>
          {s.question_note && <p className="source-note">{s.question_note}</p>}
        </div>
        {vm.question && <QuestionProgress current={vm.question.index} total={vm.question.total} answered={vm.answeredCount} />}
        <div className="room-head__end">
          {confirmEnd ? (
            <div className="confirm" role="group" aria-label="Confirm ending the interview">
              <span className="small">End the interview and see your report?</span>
              <button type="button" className="btn btn--danger btn--sm" onClick={endInterview}>
                End
              </button>
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setConfirmEnd(false)} autoFocus>
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => setConfirmEnd(true)}
              disabled={media.status === "recording" || vm.phase === "saving"}
            >
              End interview
            </button>
          )}
        </div>
      </div>

      {vm.phase === "loading" && (
        <StatusMessage
          variant="loading"
          title={s.question_source === "gemini" ? "Gemini is writing your next question…" : "Loading the next question…"}
        />
      )}

      {vm.phase === "considering" && (
        <StatusMessage
          variant="loading"
          title="The interviewer is thinking about your answer…"
          actions={
            <button type="button" className="btn btn--secondary" onClick={vm.skipFollowUp}>
              Skip to the next question
            </button>
          }
        >
          Your answer is saved. If there is a follow-up question, it comes next.
        </StatusMessage>
      )}

      {vm.phase === "error" && (
        <StatusMessage
          variant="error"
          title="The question could not be loaded"
          actions={
            <button type="button" className="btn btn--primary" onClick={() => void vm.loadNext()}>
              Try again
            </button>
          }
        >
          {vm.loadError}
        </StatusMessage>
      )}

      {showQuestion && vm.question && (
        <div className="room">
          <div className="room__question stack-md">
            {vm.justSaved && vm.phase === "answering" && (
              <p className="saved-note" role="status">
                <span className="saved-note__icon" aria-hidden="true">✓</span>
                Answer {vm.justSaved} saved. Results will be in your report.
              </p>
            )}
            <div ref={questionRef} tabIndex={-1} className="focus-target">
              <QuestionCard
                question={vm.question}
                recording={media.status === "recording"}
                interviewer={s.interviewer}
                isRetry={s.is_retry}
              />
            </div>
          </div>

          <div className="room__main stack-md">
            {/* While reviewing a video answer, its replay takes the place of the live view. */}
            {cameraOn && media.recording ? null : cameraOn ? (
              <CameraPreview
                stream={media.stream}
                recording={media.status === "recording"}
                placeholder={media.status === "error" ? "Camera not available" : "Starting camera…"}
              />
            ) : (
              <div className={`stage${media.status === "recording" ? " stage--recording" : ""}`}>
                <span className="stage__orb">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z" />
                  </svg>
                </span>
                <p>{media.status === "recording" ? "Listening…" : "Microphone only"}</p>
              </div>
            )}

            {vm.phase === "answering" && (
              <>
                {media.status === "error" ? (
                  <StatusMessage
                    variant="error"
                    title="We cannot access your microphone"
                    actions={
                      <button type="button" className="btn btn--primary" onClick={() => void media.open()}>
                        Try again
                      </button>
                    }
                  >
                    {media.error}
                    <PermissionHelp device="microphone" />
                  </StatusMessage>
                ) : (
                  <RecordingControls
                    status={media.status}
                    elapsed={media.elapsed}
                    level={media.level}
                    maxSeconds={MAX_ANSWER_SECONDS}
                    recording={media.recording}
                    hasVideo={cameraOn}
                    submitLabel={vm.isLastQuestion ? "Submit and finish" : s.follow_ups ? "Submit answer" : "Submit and next question"}
                    onRecord={() => void media.start()}
                    onStop={media.stop}
                    onDiscard={media.discard}
                    onSubmit={() => void submit()}
                  />
                )}
                {vm.submitError && (
                  <StatusMessage
                    variant="error"
                    title="Your answer could not be saved"
                    actions={
                      media.recording && (
                        <button type="button" className="btn btn--primary" onClick={() => void submit()}>
                          Retry submission
                        </button>
                      )
                    }
                  >
                    {vm.submitError}
                  </StatusMessage>
                )}
              </>
            )}

            {vm.phase === "saving" && <StatusMessage variant="loading" title="Saving your answer…" />}
          </div>

          <aside className="room__side stack-md" aria-label="Analysis">
            <AnalysisQueue results={analysis.results} jobFor={analysis.jobFor} />
            {cameraOn && s.consent_video_analysis && <GazeObservation state={gaze} onRetry={gaze.retry} cameraError={media.error} />}
          </aside>
        </div>
      )}
    </div>
  );
}
