import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { GazeDirection, GazeResult } from "../domain/types"; // load the types GazeDirection, GazeResult from our own "types" file
import { estimateGaze } from "../services/gazeApi"; // load estimateGaze from our own "gazeApi" file
import { FrameGrabber } from "../services/mediaService"; // load FrameGrabber from our own "mediaService" file

/** One sample = this many frames, taken this far apart, every SAMPLE_EVERY_MS while recording. */
const FRAMES_PER_SAMPLE = 3; // three pictures for one check
const FRAME_GAP_MS = 400; // 0.4 seconds between pictures
const SAMPLE_EVERY_MS = 3000; // one check every 3 seconds

/**
 * - off: the camera is off for this interview
 * - no-consent: camera on, but the candidate did not opt in to camera cues
 * - unavailable: camera cues allowed, but no camera picture (blocked, missing or failed)
 * - waiting: ready; sampling starts when recording starts
 * - loading: first request in flight (the model loads on first use)
 * - live: at least one estimate received for this take
 * - error: the last request failed; sampling paused until retry
 */
export type GazeStatus = "off" | "no-consent" | "unavailable" | "waiting" | "loading" | "live" | "error"; // the possible states

export type GazeTally = Record<GazeDirection | "no_face", number>; // a counter for each direction

const EMPTY_TALLY: GazeTally = { toward_screen: 0, left: 0, right: 0, up: 0, down: 0, no_face: 0 }; // all counters at zero

export interface GazeState { // what the page can see
  status: GazeStatus; // the state now
  latest: GazeResult | null; // the last result
  /** Samples of the current take by direction. In memory only; never stored or uploaded. */
  tally: GazeTally; // the counters
  samples: number; // number of checks
  error: string | null; // the error text
} // end of GazeState

interface Options { // what this part needs to know
  cameraOn: boolean; // is the camera on?
  consent: boolean; // did the user agree?
  stream: MediaStream | null; // the open camera
  /** The camera could not be opened (permission blocked, missing device...). */
  cameraError: boolean; // did the camera fail?
  recording: boolean; // is an answer being recorded?
} // end of Options

/**
 * ViewModel for the approximate gaze observation. While a take is recording, it grabs a few
 * small frames every few seconds, sends them to the local backend and keeps only the result.
 */
export function useGazeObservation({ cameraOn, consent, stream, cameraError, recording }: Options) { // follows where the eyes look
  const [latest, setLatest] = useState<GazeResult | null>(null); // the last result
  const [tally, setTally] = useState<GazeTally>(EMPTY_TALLY); // the counters
  const [samples, setSamples] = useState(0); // number of checks
  const [requestState, setRequestState] = useState<"idle" | "loading" | "error">("idle"); // the state of the request
  const [error, setError] = useState<string | null>(null); // the error text
  const [retryKey, setRetryKey] = useState(0); // changes when the user tries again
  const failed = useRef(false); // did it fail before?

  const hasVideo = !!stream && stream.getVideoTracks().some((t) => t.readyState === "live"); // is there a working camera?
  const allowed = cameraOn && consent && hasVideo && !cameraError; // may we use it?

  // A new take starts a new tally.
  useEffect(() => { // run this code after the screen updates
    if (!recording) return; // only when a recording starts
    setTally(EMPTY_TALLY); // all counters back to zero
    setSamples(0); // no checks yet
    setLatest(null); // no result yet
  }, [recording]); // end of this effect; re-created or re-run when recording changes

  useEffect(() => { // run this code after the screen updates
    if (!allowed || !recording || !stream || failed.current) return; // stop if something is missing
    const grabber = new FrameGrabber(stream); // takes the pictures
    const controller = new AbortController(); // lets us stop the request
    let busy = false; // is a check running?
    let timer = 0; // the repeating timer

    const sample = async () => { // do one check
      if (busy) return; // not two at the same time
      busy = true; // now it is running
      try { // try the steps below and catch any error
        const frames: Blob[] = []; // the pictures
        for (let i = 0; i < FRAMES_PER_SAMPLE && !controller.signal.aborted; i++) { // take three pictures
          if (i) await new Promise((r) => window.setTimeout(r, FRAME_GAP_MS)); // wait a little between them
          const f = await grabber.grab(); // take one picture
          if (f) frames.push(f); // keep it
        } // end of this loop
        if (controller.signal.aborted || frames.length === 0) return; // stop if there is nothing to send
        setRequestState((s) => (s === "idle" ? "loading" : s)); // show that the first one is loading
        const result = await estimateGaze(frames, controller.signal); // ask the server for the direction
        frames.length = 0; // drop the frames; only the estimate is kept
        if (controller.signal.aborted) return; // ignore a stopped request
        setLatest(result); // show the result
        setSamples((n) => n + 1); // count the check
        setTally((t) => { // change the counters
          const key = result.direction ?? "no_face"; // the direction, or "no face"
          return { ...t, [key]: t[key] + 1 }; // add one to it
        }); // end of this small function
        setRequestState("idle"); // the request is done
        setError(null); // no error
      } catch (e) { // if something went wrong
        if (controller.signal.aborted) return; // ignore a stopped request
        failed.current = true; // remember that it failed
        setRequestState("error"); // show the error state
        setError(e instanceof Error ? e.message : "Gaze estimation failed."); // show the error text
        window.clearInterval(timer); // stop checking
      } finally { // always do this at the end
        busy = false; // the check is over
      } // end of the clean-up part
    }; // end of sample

    void sample(); // do the first check now
    timer = window.setInterval(() => void sample(), SAMPLE_EVERY_MS); // then repeat every 3 seconds
    return () => { // when the recording ends
      window.clearInterval(timer); // stop repeating
      controller.abort(); // stop the request
      grabber.close(); // let go of the camera
    }; // end of the returned result
  }, [allowed, recording, stream, retryKey]); // end of this effect; re-created or re-run when allowed, recording, stream, retryKey changes

  const retry = useCallback(() => { // try again after an error
    failed.current = false; // forget the failure
    setError(null); // remove the error text
    setRequestState("idle"); // back to the start state
    setRetryKey((k) => k + 1); // this starts the checks again
  }, []); // end of retry; set up only once

  let status: GazeStatus; // find the state to show
  if (!cameraOn) status = "off"; // the camera is off
  else if (!consent) status = "no-consent"; // the user did not agree
  else if (cameraError || (stream && !hasVideo)) status = "unavailable"; // there is no picture
  else if (requestState === "error") status = "error"; // the last request failed
  else if (latest || samples > 0) status = "live"; // there are results
  else if (requestState === "loading" || (recording && hasVideo)) status = "loading"; // the first result is coming
  else status = "waiting"; // waiting for a recording

  const state: GazeState = { status, latest, tally, samples, error }; // put everything together
  return { ...state, retry }; // what the page can use
} // end of useGazeObservation function

export type GazeViewModel = ReturnType<typeof useGazeObservation>; // the type of these values
