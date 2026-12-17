import { Link, useNavigate } from "react-router-dom"; // load Link, useNavigate from page navigation tools
import { useState } from "react"; // load useState from React, the screen-building library
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { useDeviceCheck } from "../../viewmodels/useDeviceCheck"; // load useDeviceCheck from our own "useDeviceCheck" file
import { setupDraft } from "../../services/setupDraft"; // load setupDraft from our own "setupDraft" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor } from "../../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor from our own "options" file
import StepIndicator from "../components/StepIndicator"; // load StepIndicator from our own "StepIndicator" file
import StatusMessage from "../components/StatusMessage"; // load StatusMessage from our own "StatusMessage" file
import CameraPreview from "../components/CameraPreview"; // load CameraPreview from our own "CameraPreview" file
import MicLevelMeter from "../components/MicLevelMeter"; // load MicLevelMeter from our own "MicLevelMeter" file
import DeviceStatusBadge from "../components/DeviceStatusBadge"; // load DeviceStatusBadge from our own "DeviceStatusBadge" file
import PermissionHelp from "../components/PermissionHelp"; // load PermissionHelp from our own "PermissionHelp" file

// Step 2: test microphone and camera, and give consent for analysis.
export default function DeviceCheckPage() { // the page to test microphone and camera
  const headingRef = usePageTitle("Check your devices"); // the title of the page
  const navigate = useNavigate(); // lets us change the page
  const [config] = useState(() => setupDraft.load()); // the choices from the setup page
  const vm = useDeviceCheck(config); // the data and functions of this page

  if (!config) { // are there no choices?
    return ( // return what to show on screen
      <div className="narrow stack-lg">{/* a narrow page */}
        <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
          Check your devices{/* the heading text */}
        </h1>{/* end of this h1 element */}
        <StatusMessage // show a message box
          variant="empty" // in the empty style
          title="Choose your interview first" // the title of the message
          actions={ // buttons shown with the message
            <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
              Go to interview setup{/* the link text */}
            </Link> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          We need your job role, level and interview type before testing devices.{/* the explanation */}
        </StatusMessage>{/* end of this StatusMessage element */}
      </div> // end of the "narrow" part
    ); // end of the returned result
  } // end of this if check

  async function onStart() { // when the start button is pressed
    const id = await vm.start(); // start the interview
    if (id) navigate(`/interview/${id}`); // open the interview page
    else document.getElementById("start-blockers")?.focus(); // otherwise go to the list of problems
  } // end of onStart function

  const micBusy = vm.mic.status === "checking"; // is the microphone being opened?
  const camBusy = vm.camera.status === "checking"; // is the camera being opened?

  return ( // return what to show on screen
    <div className="stack-lg">{/* the page */}
      <StepIndicator current={1} />{/* step 2 of 4 */}
      <div className="page-head">{/* the top of the page */}
        <div>{/* a box to group content */}
          <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
            Check your devices{/* the heading text */}
          </h1>{/* end of this h1 element */}
          <p className="lead">Test your microphone and choose what is analysed.</p>{/* a short introduction */}
        </div>{/* end of this div element */}
        <div className="card config-summary">{/* a box with the choices */}
          <p className="config-summary__role">{config.job_role}</p>{/* the job role */}
          <p className="muted small">{/* the line with details */}
            {labelFor(EXPERIENCE_LEVELS, config.experience_level)} · {labelFor(INTERVIEW_TYPES, config.interview_type)}{/* level and kind of interview */}
          </p>{/* end of the "muted" part */}
          <Link to="/setup" className="small">{/* a link to change them */}
            Change<span className="visually-hidden"> interview choices</span>{/* the link text */}
          </Link>{/* end of the "small" part */}
        </div>{/* end of the "card" part */}
      </div>{/* end of the "page-head" part */}

      <div className="device-grid">{/* the two boxes side by side */}
        <section className="card device" aria-labelledby="mic-title">{/* the microphone box */}
          <div className="device__head">{/* its top row */}
            <h2 id="mic-title" className="h3">{/* its heading */}
              Microphone <span className="required-tag">Required</span>{/* with the label "Required" */}
            </h2>{/* end of the "h3" part */}
            <DeviceStatusBadge status={vm.mic.status} />{/* its state */}
          </div>{/* end of the "device__head" part */}

          {vm.mic.status === "ready" ? ( // does the microphone work?
            <div className="stack-md">{/* a column with space */}
              {vm.microphones.length > 1 && ( // is there more than one?
                <div className="field">{/* the field to choose one */}
                  <label className="field__label" htmlFor="mic-select">{/* the name of the field */}
                    Which microphone{/* the text of the name */}
                  </label>{/* end of the "field__label" part */}
                  <select // the list to choose from
                    id="mic-select" // its id
                    className="input" // its look
                    value={vm.micId ?? ""} // the chosen microphone
                    onChange={(e) => vm.chooseMic(e.target.value)} // change the microphone
                  >{/* end of this select element */}
                    {vm.micId && !vm.microphones.some((m) => m.id === vm.micId) && <option value={vm.micId}>Default</option>}{/* add "Default" when the chosen one is not in the list */}
                    {vm.microphones.map((m) => ( // go through the microphones
                      <option key={m.id} value={m.id}>{/* one choice */}
                        {m.label}{/* its name */}
                      </option> // end of this option element
                    ))}{/* end of this list */}
                  </select>{/* end of this select element */}
                </div> // end of the "field" part
              )}{/* end of this optional part */}
              <div className="mic-check">{/* the loudness part */}
                <MicLevelMeter level={vm.level} active />{/* the loudness bars */}
                <p className="small" aria-live="polite">{/* the text, also read by screen readers */}
                  {vm.heardSound ? "Microphone is working." : "Speak to test the level."}{/* was any sound heard? */}
                </p>{/* end of the "small" part */}
              </div>{/* end of the "mic-check" part */}
              <div className="stack-sm">{/* a column with small space */}
                <button // a button
                  type="button" // a normal button that does not submit a form
                  className="btn btn--secondary" // the look of the button
                  onClick={vm.recordTestClip} // make a test recording
                  disabled={vm.testClip.status === "recording"} // off while recording
                >{/* end of this button element */}
                  {vm.testClip.status === "recording" // the text while recording
                    ? `Recording test… ${vm.testClip.secondsLeft}s` // with the seconds left
                    : vm.testClip.url // is there a recording already?
                      ? "Record test clip again" // then offer to do it again
                      : "Record a test clip"}{/* otherwise offer the first one */}
                </button>{/* end of this button element */}
                {vm.testClip.url && vm.testClip.status === "ready" && ( // is the test recording ready?
                  <audio src={vm.testClip.url} controls aria-label="Play back your microphone test clip" /> // a player to listen to it
                )}{/* end of this optional part */}
                {vm.testClip.status === "ready" && vm.testClipSilent && ( // was it silent?
                  <StatusMessage variant="warning" compact title="No sound was picked up">{/* show a warning */}
                    This microphone sent silence.{" "}{/* the problem */}
                    {vm.microphones.length > 1 // is there another microphone?
                      ? "Choose another microphone above, then record the test clip again." // advise to change it
                      : "Check that it is plugged in and not muted, then record again."}{/* advise to check it */}
                  </StatusMessage> // end of this StatusMessage element
                )}{/* end of this optional part */}
              </div>{/* end of the "stack-sm" part */}
            </div> // end of the "stack-md" part
          ) : ( // otherwise show this
            <div className="stack-md">{/* a column with space */}
              {(vm.mic.status === "blocked" || vm.mic.status === "error") && ( // was there a problem?
                <StatusMessage variant="error" compact title={vm.mic.status === "blocked" ? "Microphone access was blocked" : "Microphone not available"}>{/* show the problem */}
                  {vm.mic.message}{/* the reason */}
                </StatusMessage> // end of this StatusMessage element
              )}{/* end of this part */}
              {vm.mic.status === "blocked" && <PermissionHelp device="microphone" />}{/* help when access was blocked */}
              <button type="button" className="btn btn--primary" onClick={vm.checkMic} disabled={micBusy}>{/* the test button */}
                {micBusy ? "Waiting for permission…" : vm.mic.status === "idle" ? "Test microphone" : "Try again"}{/* its text depends on the state */}
              </button>{/* end of the "btn" part */}
            </div> // end of the "stack-md" part
          )}{/* end of this part */}
        </section>{/* end of the "card" part */}

        <section className="card device" aria-labelledby="cam-title">{/* the camera box */}
          <div className="device__head">{/* its top row */}
            <h2 id="cam-title" className="h3">{/* its heading */}
              Camera <span className="optional-tag">Optional</span>{/* with the label "Optional" */}
            </h2>{/* end of the "h3" part */}
            {vm.useCamera && <DeviceStatusBadge status={vm.camera.status} />}{/* its state, if it is wanted */}
          </div>{/* end of the "device__head" part */}
          <label className="switch">{/* the switch for the camera */}
            <input type="checkbox" role="switch" checked={vm.useCamera} onChange={(e) => vm.toggleCamera(e.target.checked)} />{/* the tick box behind it */}
            <span className="switch__track" aria-hidden="true" />{/* the drawing of the switch */}
            <span>Use my camera during the interview</span>{/* its text */}
          </label>{/* end of the "switch" part */}

          {vm.useCamera ? ( // is the camera wanted?
            <div className="stack-md">{/* a column with space */}
              <CameraPreview stream={vm.cameraStream} placeholder={camBusy ? "Waiting for permission…" : "Camera not started"} />{/* the camera picture */}
              {(vm.camera.status === "blocked" || vm.camera.status === "error") && ( // was there a problem?
                <>{/* group of elements without an extra box */}
                  <StatusMessage variant="error" compact title={vm.camera.status === "blocked" ? "Camera access was blocked" : "Camera not available"}>{/* show the problem */}
                    {vm.camera.message}{/* the reason */}
                  </StatusMessage>{/* end of this StatusMessage element */}
                  {vm.camera.status === "blocked" && <PermissionHelp device="camera" />}{/* help when access was blocked */}
                </> // end of the group of elements
              )}{/* end of this part */}
              {vm.camera.status !== "ready" && ( // is it not working yet?
                <button type="button" className="btn btn--primary" onClick={vm.checkCamera} disabled={camBusy}>{/* the test button */}
                  {camBusy ? "Waiting for permission…" : vm.camera.status === "idle" ? "Test camera" : "Try again"}{/* its text depends on the state */}
                </button> // end of the "btn" part
              )}{/* end of this optional part */}
            </div> // end of the "stack-md" part
          ) : ( // otherwise show this
            <p className="muted">Audio only.</p> // text when the camera is off
          )}{/* end of this part */}
        </section>{/* end of the "card" part */}
      </div>{/* end of the "device-grid" part */}

      <section className="card consent" aria-labelledby="consent-title">{/* the box for the permissions */}
        <h2 id="consent-title" className="h3">{/* its heading */}
          Consent{/* the heading text */}
        </h2>{/* end of the "h3" part */}
        <div className="stack-md">{/* a column with space */}
          <label className="check">{/* the first permission */}
            <input type="checkbox" checked={vm.consentAudio} onChange={(e) => vm.setConsentAudio(e.target.checked)} aria-describedby="consent-audio-desc" />{/* the tick box */}
            <span>{/* its text */}
              <strong>Record and analyse my answers</strong> <span className="required-tag">Required</span>{/* the main text with the label "Required" */}
              <span className="check__desc" id="consent-audio-desc">{/* the explanation */}
                Transcript, delivery and text emotion feedback.{/* what the sound is used for */}
              </span>{/* end of the "check__desc" part */}
            </span>{/* end of this span element */}
          </label>{/* end of the "check" part */}
          <label className={`check${!vm.useCamera ? " check--disabled" : ""}`}>{/* the second permission; grey without camera */}
            <input // an input field
              type="checkbox" // a tick box
              checked={vm.consentVideo} // is it ticked?
              disabled={!vm.useCamera} // off without a camera
              onChange={(e) => vm.setConsentVideo(e.target.checked)} // remember the choice
              aria-describedby="consent-video-desc" // its explanation
            />{/* end of this input element */}
            <span>{/* its text */}
              <strong>Estimate gaze direction</strong> <span className="optional-tag">Optional</span>{/* the main text with the label "Optional" */}
              <span className="check__desc" id="consent-video-desc">{/* the explanation */}
                {vm.useCamera // is the camera wanted?
                  ? "An approximate observation from a few camera frames. Frames are not saved." // what the pictures are used for
                  : "Requires the camera."}{/* it needs the camera */}
              </span>{/* end of the "check__desc" part */}
            </span>{/* end of this span element */}
          </label>{/* end of this label element */}
        </div>{/* end of the "stack-md" part */}
      </section>{/* end of the "card" part */}

      {vm.attemptedStart && vm.blockers.length > 0 && ( // was start pressed while something is missing?
        <div className="error-summary" id="start-blockers" tabIndex={-1} role="alert">{/* the list of problems */}
          <p className="error-summary__title">Before you start</p>{/* its title */}
          <ul>{/* start a bullet list */}
            {vm.blockers.map((b) => ( // go through the problems
              <li key={b}>{b}</li> // one problem
            ))}{/* end of this list */}
          </ul>{/* end of this ul element */}
        </div> // end of the "error-summary" part
      )}{/* end of this optional part */}
      {vm.startError && ( // did the start fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          title="The interview could not start" // the title of the message
          actions={ // buttons shown with the message
            <button type="button" className="btn btn--secondary" onClick={onStart}>{/* the button */}
              Try again{/* the button text */}
            </button> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {vm.startError}{/* the reason */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      <div className="btn-row">{/* the row of buttons */}
        <Link to="/setup" className="btn btn--ghost">{/* a link back to the setup page */}
          Back{/* the link text */}
        </Link>{/* end of the "btn" part */}
        <button type="button" className="btn btn--primary btn--lg" onClick={onStart} disabled={vm.starting}>{/* the start button, off while starting */}
          {vm.starting // is it starting?
            ? config.use_gemini // does Gemini write the questions?
              ? "Gemini is writing your questions…" // say so
              : config.profile_text // is there a CV?
                ? "Choosing your questions…" // say that questions are being chosen
                : "Starting…" // the general text
            : "Start interview"}{/* the normal text */}
        </button>{/* end of the "btn" part */}
      </div>{/* end of the "btn-row" part */}
    </div> // end of the "stack-lg" part
  ); // end of the returned result
} // end of DeviceCheckPage function
