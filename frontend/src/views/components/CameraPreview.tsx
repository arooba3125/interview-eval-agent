import { useEffect, useRef } from "react"; // load useEffect, useRef from React, the screen-building library

interface Props { // the inputs this component accepts
  stream: MediaStream | null; // the open camera
  label?: string; // text for screen readers
  placeholder?: string; // text shown when the camera is off
  recording?: boolean; // is it recording now?
} // end of Props

/** Live, mirrored self-view. Muted so the candidate does not hear themselves. */
export default function CameraPreview({ stream, label = "Your camera preview", placeholder = "Camera is off", recording }: Props) { // shows the user their own camera picture
  const ref = useRef<HTMLVideoElement>(null); // a link to the video element
  useEffect(() => { // run this code after the screen updates
    if (ref.current) ref.current.srcObject = stream; // connect the camera to the video
  }, [stream]); // end of this effect; re-created or re-run when stream changes
  const hasVideo = !!stream && stream.getVideoTracks().length > 0; // is there a picture?
  return ( // return what to show on screen
    <div className={`camera${recording ? " camera--recording" : ""}`}>{/* the frame */}
      {hasVideo ? ( // show the picture if there is one
        <video ref={ref} autoPlay muted playsInline aria-label={label} /> // the video, without sound
      ) : ( // otherwise show this
        <div className="camera__placeholder">{/* otherwise a simple box */}
          <span aria-hidden="true" className="camera__icon">{/* the symbol, hidden from screen readers */}
            ◎{/* the symbol itself */}
          </span>{/* end of the "camera__icon" part */}
          <span>{placeholder}</span>{/* the text */}
        </div> // end of the "camera__placeholder" part
      )}{/* end of this part */}
      {recording && ( // only while recording
        <span className="camera__rec">{/* the "REC" sign */}
          <span className="rec-dot" aria-hidden="true" /> REC{/* a red dot and the text */}
        </span> // end of the "camera__rec" part
      )}{/* end of this optional part */}
    </div> // end of this div element
  ); // end of the returned result
} // end of CameraPreview function
