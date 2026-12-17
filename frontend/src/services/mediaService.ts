// Browser camera/microphone access. Plain functions, no React.

export type MediaErrorKind = "denied" | "not-found" | "in-use" | "insecure" | "unsupported" | "unknown"; // the possible problems with camera or microphone

export class MediaAccessError extends Error { // our own error type for these problems
  constructor( // runs when the error is made
    readonly kind: MediaErrorKind, // the kind of problem
    message: string, // the error text
  ) { // end of the inputs
    super(message); // give the text to the normal error
    this.name = "MediaAccessError"; // the name of this error type
  } // end of this part
} // end of MediaAccessError

export function isMediaSupported(): boolean { // can this browser record?
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined"; // check that the needed functions exist
} // end of isMediaSupported function

function toMediaError(e: unknown): MediaAccessError { // turn a browser error into our own error
  const name = e instanceof DOMException ? e.name : ""; // the name of the browser error
  switch (name) { // choose by name
    case "NotAllowedError": // the user said no
    case "SecurityError": // or the browser said no
      return new MediaAccessError("denied", "Permission was blocked. Allow access in your browser's site settings, then try again."); // explain how to allow it
    case "NotFoundError": // no device
    case "OverconstrainedError": // or no fitting device
      return new MediaAccessError("not-found", "No matching device was found. Connect one and try again."); // ask to connect one
    case "NotReadableError": // the device is in use
    case "AbortError": // or it stopped
      return new MediaAccessError("in-use", "The device is busy. Close other apps that may be using it, then try again."); // ask to close other apps
    default: // anything else
      return new MediaAccessError("unknown", "The device could not be opened. Try again or use another browser."); // a general message
  } // end of this part
} // end of toMediaError function

const MIC_KEY = "iea.microphoneId"; // the name used in the browser's storage

/** The microphone the candidate picked on the device check page (kept on this device only). */
export const micPreference = { // remembers the chosen microphone
  get(): string | null { // read it
    try { // try the steps below and catch any error
      return localStorage.getItem(MIC_KEY); // the saved id
    } catch { // if something went wrong
      return null; // give back nothing
    } // end of the error handling
  }, // end of the get call
  set(id: string | null): void { // save it
    try { // try the steps below and catch any error
      if (id) localStorage.setItem(MIC_KEY, id); // store the id
      else localStorage.removeItem(MIC_KEY); // or delete it
    } catch { // if something went wrong
      /* storage unavailable: the choice lasts for this page only */
    } // end of the error handling
  }, // end of the set call
}; // end of micPreference

export interface MicOption { // one microphone in the list
  id: string; // its id
  label: string; // its name
} // end of MicOption

/** Audio inputs the browser can see. Labels are only filled in once permission is granted. */
export async function listMicrophones(): Promise<MicOption[]> { // list all microphones
  if (!navigator.mediaDevices?.enumerateDevices) return []; // an empty list if the browser can not do it
  const devices = await navigator.mediaDevices.enumerateDevices(); // ask for all devices
  return devices // work with the list
    .filter((d) => d.kind === "audioinput" && d.deviceId) // only sound inputs
    .map((d, i) => ({ id: d.deviceId, label: d.label || `Microphone ${i + 1}` })); // id and name, or a number if there is no name
} // end of listMicrophones function

export async function openStream(opts: { audio: boolean; video: boolean; micId?: string | null }): Promise<MediaStream> { // turn on microphone and camera
  if (!window.isSecureContext) { // is the page secure?
    throw new MediaAccessError("insecure", "Camera and microphone need a secure page (https or localhost)."); // explain the problem
  } // end of this if check
  if (!isMediaSupported()) { // can the browser record?
    throw new MediaAccessError("unsupported", "This browser cannot record audio. Try a recent Chrome, Edge, Firefox or Safari."); // explain the problem
  } // end of this if check
  // Automatic gain control is off so the recording keeps real loudness changes, which the
  // relative-volume delivery measurement compares (AGC would flatten them).
  const audio: MediaTrackConstraints = { echoCancellation: true, noiseSuppression: true, autoGainControl: false }; // remove echo and noise, but keep the real loudness
  if (opts.micId) audio.deviceId = { exact: opts.micId }; // use the chosen microphone
  try { // try the steps below and catch any error
    return await navigator.mediaDevices.getUserMedia({ // ask the browser for access
      audio: opts.audio ? audio : false, // sound, if wanted
      video: opts.video ? { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" } : false, // front camera in HD size, if wanted
    }); // end of the returned result
  } catch (e) { // if something went wrong
    // A saved microphone that is no longer plugged in: forget it and fall back to the default.
    const name = e instanceof DOMException ? e.name : ""; // the name of the error
    if (opts.micId && (name === "OverconstrainedError" || name === "NotFoundError")) { // is the saved microphone gone?
      micPreference.set(null); // forget it
      return openStream({ ...opts, micId: null }); // try again with the normal one
    } // end of this if check
    throw toMediaError(e); // pass on a clear error
  } // end of the error handling
} // end of openStream function

export function stopStream(stream: MediaStream | null): void { // turn off microphone and camera
  stream?.getTracks().forEach((t) => t.stop()); // stop every track
} // end of stopStream function

/** First container the browser can record. Safari records mp4, others webm. */
export function pickMimeType(hasVideo: boolean): string | undefined { // choose a file type for the recording
  const candidates = hasVideo // the list depends on the camera
    ? ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm", "video/mp4"] // types with picture
    : ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"]; // types with sound only
  return candidates.find((t) => MediaRecorder.isTypeSupported?.(t)); // the first one the browser can do
} // end of pickMimeType function

export function createRecorder(stream: MediaStream): MediaRecorder { // make the recorder
  const mimeType = pickMimeType(stream.getVideoTracks().length > 0); // the fitting file type
  return mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream); // use it, or let the browser choose
} // end of createRecorder function

/**
 * Grabs still frames from a stream's camera track as small JPEGs, using an off-screen video
 * element. Frames exist only in memory until the caller drops them.
 */
export class FrameGrabber { // takes pictures from the camera
  private video: HTMLVideoElement; // a hidden video element
  private canvas = document.createElement("canvas"); // a hidden drawing area
  private ready: Promise<void>; // tells when the video is running

  constructor(stream: MediaStream, private maxWidth = 640) { // set it up, pictures at most 640 pixels wide
    this.video = document.createElement("video"); // make the video element
    this.video.muted = true; // no sound
    this.video.playsInline = true; // do not open full screen on phones
    this.video.srcObject = new MediaStream(stream.getVideoTracks()); // show the camera in it
    this.ready = this.video.play().then(() => undefined); // start it
  } // end of the constructor call

  async grab(quality = 0.8): Promise<Blob | null> { // take one picture
    await this.ready; // wait until the video runs
    const { videoWidth: w, videoHeight: h } = this.video; // its width and height
    if (!w || !h) return null; // stop if there is no picture
    const scale = Math.min(1, this.maxWidth / w); // make it smaller if needed
    this.canvas.width = Math.round(w * scale); // the new width
    this.canvas.height = Math.round(h * scale); // the new height
    const ctx = this.canvas.getContext("2d"); // the drawing tool
    if (!ctx) return null; // stop if there is none
    ctx.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height); // draw the current picture
    return new Promise((resolve) => this.canvas.toBlob(resolve, "image/jpeg", quality)); // turn it into a JPEG file
  } // end of this part

  close(): void { // clean up
    this.video.pause(); // stop the video
    this.video.srcObject = null; // let go of the camera
    this.canvas.width = 0; // free the memory
  } // end of the close call
} // end of FrameGrabber

/**
 * Calls `onLevel` about 15 times a second with the input loudness (0..1).
 * Returns a function that stops the meter.
 */
export function startLevelMeter(stream: MediaStream, onLevel: (level: number) => void): () => void { // measure how loud the microphone is
  const AudioCtx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext; // the browser's sound tool (old Safari has another name)
  if (!AudioCtx || stream.getAudioTracks().length === 0) return () => {}; // do nothing without sound
  const ctx = new AudioCtx(); // start the sound tool
  const analyser = ctx.createAnalyser(); // a tool to read the sound
  analyser.fftSize = 512; // read 512 samples at a time
  ctx.createMediaStreamSource(stream).connect(analyser); // connect the microphone to it
  const data = new Uint8Array(analyser.fftSize); // a place for the samples
  const timer = window.setInterval(() => { // repeat this
    // An AudioContext created before any click starts "suspended" and reads as silence.
    // Resume it (allowed once the user has interacted) and only report real readings.
    if (ctx.state !== "running") { // is it paused?
      void ctx.resume().catch(() => {}); // try to wake it up
      return; // stop here
    } // end of this if check
    analyser.getByteTimeDomainData(data); // read the samples
    let sum = 0; // start at zero
    for (const v of data) sum += ((v - 128) / 128) ** 2; // add the squares of all samples
    onLevel(Math.min(1, Math.sqrt(sum / data.length) * 4)); // report the loudness from 0 to 1
  }, 66); // every 66 milliseconds
  return () => { // give back a function that stops it
    window.clearInterval(timer); // stop repeating
    void ctx.close(); // close the sound tool
  }; // end of the returned result
} // end of startLevelMeter function
