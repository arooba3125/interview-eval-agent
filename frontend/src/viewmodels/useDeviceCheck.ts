import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { InterviewConfig } from "../domain/types"; // load the type InterviewConfig from our own "types" file
import { interviewApi } from "../services/interviewApi"; // load interviewApi from our own "interviewApi" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file
import { setupDraft } from "../services/setupDraft"; // load setupDraft from our own "setupDraft" file
import { // load the names listed below
  MediaAccessError, // the media access error part
  createRecorder, // the create recorder part
  listMicrophones, // the list microphones part
  micPreference, // the mic preference part
  openStream, // the open stream part
  startLevelMeter, // the start level meter part
  stopStream, // the stop stream part
  type MediaErrorKind, // the media error kind part
  type MicOption, // the mic option part
} from "../services/mediaService"; // end of the list, all loaded from our own "mediaService" file

export type DeviceStatus = "idle" | "checking" | "ready" | "blocked" | "error"; // the possible states of a device

export interface DeviceState { // what is remembered for a device
  status: DeviceStatus; // the state now
  message: string | null; // a text for the user
  errorKind: MediaErrorKind | null; // the kind of problem
} // end of DeviceState

const IDLE: DeviceState = { status: "idle", message: null, errorKind: null }; // the state at the start
const TEST_CLIP_SECONDS = 4; // the test recording is 4 seconds long

function failure(e: unknown): DeviceState { // turn an error into a state
  if (e instanceof MediaAccessError) { // is it a known problem?
    return { status: e.kind === "denied" ? "blocked" : "error", message: e.message, errorKind: e.kind }; // show its text
  } // end of this if check
  return { status: "error", message: "Something went wrong opening the device.", errorKind: "unknown" }; // otherwise a general text
} // end of failure function

/** ViewModel for the device check and consent step. */
export function useDeviceCheck(config: InterviewConfig | null) { // everything the device check page needs
  const [mic, setMic] = useState<DeviceState>(IDLE); // state of the microphone
  const [camera, setCamera] = useState<DeviceState>(IDLE); // state of the camera
  const [micStream, setMicStream] = useState<MediaStream | null>(null); // the open microphone
  const [cameraStream, setCameraStream] = useState<MediaStream | null>(null); // the open camera
  const [level, setLevel] = useState(0); // how loud it is now
  const [heardSound, setHeardSound] = useState(false); // was any sound heard?

  const [useCamera, setUseCamera] = useState(true); // does the user want the camera?
  const [consentAudio, setConsentAudio] = useState(false); // may the sound be analysed?
  const [consentVideo, setConsentVideo] = useState(false); // may the camera be analysed?

  const [testClip, setTestClip] = useState<{ status: "idle" | "recording" | "ready"; url: string | null; secondsLeft: number }>({ // the test recording
    status: "idle", // not started yet
    url: null, // nothing to play yet
    secondsLeft: TEST_CLIP_SECONDS, // seconds left
  }); // end of testClip

  const [starting, setStarting] = useState(false); // is the interview being started?
  const [startError, setStartError] = useState<string | null>(null); // the error text
  const [attemptedStart, setAttemptedStart] = useState(false); // was the start button pressed?

  // Keep latest streams in refs so cleanup on unmount releases them.
  const streams = useRef<{ mic: MediaStream | null; cam: MediaStream | null }>({ mic: null, cam: null }); // the open devices, for cleaning up
  streams.current = { mic: micStream, cam: cameraStream }; // always keep the newest ones
  useEffect(() => () => { // when the page is left
    stopStream(streams.current.mic); // turn off the microphone
    stopStream(streams.current.cam); // turn off the camera
  }, []); // end of this effect; set up only once

  // Microphones the browser can see, and the one in use.
  const [microphones, setMicrophones] = useState<MicOption[]>([]); // the list of microphones
  const [micId, setMicId] = useState<string | null>(() => micPreference.get()); // the chosen microphone
  // Loudest level seen while the test clip was recording; null before the first clip.
  const clipPeak = useRef(0); // the loudest sound of the test
  const clipRecording = useRef(false); // is the test running?
  const [testClipSilent, setTestClipSilent] = useState<boolean | null>(null); // was the test silent?

  useEffect(() => { // run this code after the screen updates
    if (!micStream) return; // stop if there is no microphone
    return startLevelMeter(micStream, (l) => { // measure the loudness
      setLevel(l); // show it
      if (l > 0.08) setHeardSound(true); // remember that sound was heard
      if (clipRecording.current) clipPeak.current = Math.max(clipPeak.current, l); // remember the loudest value
    }); // end of the returned result
  }, [micStream]); // end of this effect; re-created or re-run when micStream changes

  useEffect(() => () => { // when the test recording changes
    if (testClip.url) URL.revokeObjectURL(testClip.url); // free the old one
  }, [testClip.url]); // end of this effect; re-created or re-run when testClip.url changes

  const openMic = useCallback(async (id: string | null) => { // turn on a microphone
    setMic({ status: "checking", message: null, errorKind: null }); // show that it is being checked
    setHeardSound(false); // no sound yet
    setLevel(0); // loudness zero
    setTestClipSilent(null); // no test result yet
    try { // try the steps below and catch any error
      stopStream(streams.current.mic); // turn off the old one
      const s = await openStream({ audio: true, video: false, micId: id }); // ask the browser for it
      setMicStream(s); // keep it
      // Record which device actually opened (the default resolves to a real one).
      const opened = s.getAudioTracks()[0]?.getSettings().deviceId ?? null; // the device that was really opened
      setMicId(id ?? opened); // remember its id
      setMicrophones(await listMicrophones().catch(() => [])); // read the list of microphones
      setMic({ status: "ready", message: null, errorKind: null }); // show that it works
    } catch (e) { // if something went wrong
      setMicStream(null); // there is no microphone
      setMic(failure(e)); // show the problem
    } // end of the error handling
  }, []); // end of openMic; set up only once

  const checkMic = useCallback(() => openMic(micPreference.get()), [openMic]); // test the saved microphone

  /** Switch to another microphone and remember it for the interview. */
  const chooseMic = useCallback( // change the microphone
    (id: string) => { // gets the id of the new one
      micPreference.set(id); // save the choice
      setTestClip((t) => ({ ...t, status: "idle" })); // the old test no longer counts
      void openMic(id); // turn on the new one
    }, // end of this small function
    [openMic], // make it new only when openMic changes
  ); // end of chooseMic

  const checkCamera = useCallback(async () => { // test the camera
    setCamera({ status: "checking", message: null, errorKind: null }); // show that it is being checked
    try { // try the steps below and catch any error
      stopStream(streams.current.cam); // turn off the old one
      const s = await openStream({ audio: false, video: true }); // ask the browser for it
      setCameraStream(s); // keep it
      setCamera({ status: "ready", message: null, errorKind: null }); // show that it works
    } catch (e) { // if something went wrong
      setCameraStream(null); // there is no camera
      setCamera(failure(e)); // show the problem
    } // end of the error handling
  }, []); // end of checkCamera; set up only once

  const toggleCamera = useCallback((on: boolean) => { // switch the camera on or off
    setUseCamera(on); // remember the choice
    if (!on) { // was it switched off?
      stopStream(streams.current.cam); // turn it off
      setCameraStream(null); // forget it
      setCamera(IDLE); // back to the start state
      setConsentVideo(false); // take back the permission too
    } // end of this if check
  }, []); // end of toggleCamera; set up only once

  const recordTestClip = useCallback(() => { // make a short test recording
    const s = streams.current.mic; // the microphone
    if (!s) return; // stop if there is none
    const rec = createRecorder(s); // make the recorder
    const chunks: Blob[] = []; // the parts of the recording
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data); // collect every part
    rec.onstop = () => { // when the recording ends
      clipRecording.current = false; // the test is over
      const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" }); // join the parts into one file
      setTestClipSilent(blob.size === 0 || clipPeak.current < 0.02); // was it empty or too quiet?
      setTestClip({ status: "ready", url: URL.createObjectURL(blob), secondsLeft: TEST_CLIP_SECONDS }); // make it ready to play
    }; // end of rec.onstop
    clipPeak.current = 0; // start with loudness zero
    clipRecording.current = true; // the test is running
    setTestClipSilent(null); // no result yet
    rec.start(); // start recording
    setTestClip((t) => ({ status: "recording", url: t.url, secondsLeft: TEST_CLIP_SECONDS })); // show that it is recording
    let left = TEST_CLIP_SECONDS; // seconds left
    const timer = window.setInterval(() => { // repeat every second
      left -= 1; // one second less
      setTestClip((t) => ({ ...t, secondsLeft: left })); // show it
      if (left <= 0) { // is the time over?
        window.clearInterval(timer); // stop repeating
        if (rec.state !== "inactive") rec.stop(); // stop recording
      } // end of this if check
    }, 1000); // 1000 milliseconds are one second
  }, []); // end of recordTestClip; set up only once

  const blockers: string[] = []; // the things still to do
  if (mic.status !== "ready") blockers.push("Test your microphone."); // the microphone must work
  if (useCamera && camera.status !== "ready") blockers.push("Test your camera, or turn the camera off."); // the camera must work, if it is wanted
  if (!consentAudio) blockers.push("Agree to the recording and analysis of your answers."); // the user must agree

  const start = useCallback(async (): Promise<string | null> => { // start the interview
    setAttemptedStart(true); // remember that the button was pressed
    if (!config || blockers.length > 0) return null; // stop if something is missing
    setStarting(true); // show that it is starting
    setStartError(null); // remove the old error
    try { // try the steps below and catch any error
      const session = await interviewApi.createSession({ // make a new session
        ...config, // with the choices from the setup page
        consent_audio_analysis: consentAudio, // the permission for sound
        consent_video_analysis: useCamera && consentVideo, // the permission for the camera
      }); // end of session
      historyStore.save({ // save the session
        session, // the session itself
        camera_enabled: useCamera, // was the camera on?
        started_at: new Date().toISOString(), // the start time is now
        completed_at: null, // not finished yet
        results: [], // no answers yet
      }); // end of the historyStore.save call
      setupDraft.clear(); // forget the setup choices
      // Release test streams; the interview room opens its own.
      stopStream(streams.current.mic); // turn off the test microphone
      stopStream(streams.current.cam); // turn off the test camera
      return session.id; // give back the id
    } catch (e) { // if something went wrong
      setStartError(e instanceof Error ? e.message : "Could not start the interview."); // show the error
      return null; // give back nothing
    } finally { // always do this at the end
      setStarting(false); // no longer starting
    } // end of the clean-up part
  }, [config, blockers.length, consentAudio, consentVideo, useCamera]); // end of start; re-created or re-run when config, blockers.length, consentAudio, consentVideo, useCamera changes

  return { // give back these values
    mic, camera, micStream, cameraStream, level, heardSound, // the devices and the loudness
    useCamera, toggleCamera, consentAudio, setConsentAudio, consentVideo, setConsentVideo, // the choices and permissions
    checkMic, checkCamera, testClip, recordTestClip, testClipSilent, // the tests
    microphones, micId, chooseMic, // the microphones
    blockers, attemptedStart, starting, startError, start, // what is missing, and the start function
  }; // end of the returned result
} // end of useDeviceCheck function
