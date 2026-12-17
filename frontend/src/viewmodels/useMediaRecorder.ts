import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import { MediaAccessError, createRecorder, micPreference, openStream, startLevelMeter, stopStream } from "../services/mediaService"; // load MediaAccessError, createRecorder, micPreference, openStream, startLevelMeter, stopStream from our own "mediaService" file

export type RecorderStatus = "idle" | "opening" | "live" | "recording" | "recorded" | "error"; // the possible states of the recorder

export interface Recording { // one finished recording
  blob: Blob; // the file
  url: string; // an address to play it
  durationS: number; // its length in seconds
  /**
   * True when the microphone delivered no sound for the whole take (or no data at all),
   * e.g. Windows blocking desktop apps from the microphone, or a muted/wrong input.
   */
  silent: boolean; // was there no sound?
} // end of Recording

/** Below this meter level (0..1) for the whole take, the recording is treated as silent. */
const SILENCE_PEAK = 0.02; // quieter than this counts as silent
/** Meter readings (~15 per second) needed before judging silence, so very short takes are not flagged. */
const MIN_READINGS = 10; // at least 10 measurements are needed

/** ViewModel for capturing one answer from mic (and camera): record, stop, replay, discard. */
export function useMediaRecorder(opts: { video: boolean; maxSeconds: number }) { // records one answer
  const [status, setStatus] = useState<RecorderStatus>("idle"); // the state now
  const [stream, setStream] = useState<MediaStream | null>(null); // the open microphone and camera
  const [elapsed, setElapsed] = useState(0); // seconds recorded so far
  const [recording, setRecording] = useState<Recording | null>(null); // the finished recording
  const [error, setError] = useState<string | null>(null); // the error text
  const [level, setLevel] = useState(0); // how loud it is now

  const recorder = useRef<MediaRecorder | null>(null); // the browser's recorder
  const chunks = useRef<Blob[]>([]); // the parts of the recording
  const startedAt = useRef(0); // when it started
  const streamRef = useRef<MediaStream | null>(null); // the open devices, for cleaning up
  streamRef.current = stream; // always keep the newest one

  // Loudness seen during the current take.
  const isRecording = useRef(false); // is it recording now?
  const peak = useRef(0); // the loudest sound
  const readings = useRef(0); // how many measurements

  const opening = useRef<Promise<MediaStream | null> | null>(null); // the request that is running now
  const released = useRef(false); // were the devices turned off?

  // Live input level while the microphone is open.
  useEffect(() => { // run this code after the screen updates
    if (!stream) return; // stop if nothing is open
    const stopMeter = startLevelMeter(stream, (l) => { // measure the loudness
      setLevel(l); // show it
      if (isRecording.current) { // is it recording?
        readings.current += 1; // count the measurement
        peak.current = Math.max(peak.current, l); // remember the loudest value
      } // end of this if check
    }); // end of stopMeter
    return () => { // when the devices change
      stopMeter(); // stop measuring
      setLevel(0); // loudness zero
    }; // end of the returned result
  }, [stream]); // end of this effect; re-created or re-run when stream changes

  const open = useCallback(async (): Promise<MediaStream | null> => { // turn on the devices
    if (streamRef.current) return streamRef.current; // use them if they are already on
    // Share one request if open() is called again while the permission prompt is up.
    released.current = false; // they are wanted now
    if (opening.current) return opening.current; // wait for the running request
    setStatus("opening"); // show that they are being opened
    setError(null); // remove the old error
    opening.current = openStream({ audio: true, video: opts.video, micId: micPreference.get() }) // ask the browser with the saved microphone
      .then((s) => { // when it worked
        if (released.current) { // are they no longer wanted?
          stopStream(s); // turn them off again
          return null; // give back nothing
        } // end of this if check
        streamRef.current = s; // remember them
        setStream(s); // show them
        setStatus("live"); // ready to record
        return s; // give them back
      }) // end of this small function
      .catch((e) => { // when it failed
        setError(e instanceof MediaAccessError ? e.message : "Could not open the microphone."); // show the reason
        setStatus("error"); // show the error state
        return null; // give back nothing
      }) // end of this small function
      .finally(() => { // in both cases
        opening.current = null; // the request is over
      }); // end of this small function
    return opening.current; // give back the running request
  }, [opts.video]); // end of open; re-created or re-run when opts.video changes

  const stop = useCallback(() => { // stop recording
    const r = recorder.current; // the recorder
    if (r && r.state !== "inactive") r.stop(); // stop it if it is running
  }, []); // end of stop; set up only once

  const start = useCallback(async () => { // start recording
    const s = streamRef.current ?? (await open()); // the open devices, or open them now
    if (!s) return; // stop if there are none
    setRecording((old) => { // remove the old recording
      if (old) URL.revokeObjectURL(old.url); // free its memory
      return null; // give back nothing
    }); // end of this small function
    chunks.current = []; // no parts yet
    peak.current = 0; // loudness zero
    readings.current = 0; // no measurements yet
    const r = createRecorder(s); // make the recorder
    r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data); // collect every part
    r.onstop = () => { // when the recording ends
      isRecording.current = false; // no longer recording
      const blob = new Blob(chunks.current, { type: r.mimeType || "video/webm" }); // join the parts into one file
      const durationS = (performance.now() - startedAt.current) / 1000; // its length in seconds
      const silent = blob.size === 0 || (readings.current >= MIN_READINGS && peak.current < SILENCE_PEAK); // was it empty or too quiet?
      setRecording({ blob, url: URL.createObjectURL(blob), durationS, silent }); // show the recording
      setStatus("recorded"); // recording is done
    }; // end of r.onstop
    recorder.current = r; // remember the recorder
    startedAt.current = performance.now(); // remember the start time
    setElapsed(0); // the clock starts at zero
    isRecording.current = true; // now it is recording
    r.start(1000); // start; give a part every second
    setStatus("recording"); // show that it is recording
  }, [open]); // end of start; re-created or re-run when open changes

  // Timer and auto-stop at the limit.
  useEffect(() => { // run this code after the screen updates
    if (status !== "recording") return; // only while recording
    const t = window.setInterval(() => { // repeat this
      const s = (performance.now() - startedAt.current) / 1000; // seconds since the start
      setElapsed(s); // show them
      if (s >= opts.maxSeconds) stop(); // stop at the time limit
    }, 250); // four times a second
    return () => window.clearInterval(t); // stop repeating
  }, [status, opts.maxSeconds, stop]); // end of this effect; re-created or re-run when status, opts.maxSeconds, stop changes

  /** Throw away the take so the candidate can record again. */
  const discard = useCallback(() => { // delete the recording
    setRecording((old) => { // remove it
      if (old) URL.revokeObjectURL(old.url); // free its memory
      return null; // give back nothing
    }); // end of this small function
    setElapsed(0); // clock back to zero
    setStatus(streamRef.current ? "live" : "idle"); // ready again
  }, []); // end of discard; set up only once

  const release = useCallback(() => { // turn everything off
    if (recorder.current && recorder.current.state !== "inactive") { // is it still recording?
      recorder.current.onstop = null; // ignore this recording
      recorder.current.stop(); // stop it
    } // end of this if check
    isRecording.current = false; // no longer recording
    released.current = true; // the devices are not wanted any more
    stopStream(streamRef.current); // turn them off
    streamRef.current = null; // forget them
    setStream(null); // nothing to show
  }, []); // end of release; set up only once

  useEffect(() => () => release(), [release]); // turn everything off when the page is left

  return { status, stream, elapsed, recording, error, level, open, start, stop, discard, release }; // what the page can use
} // end of useMediaRecorder function
