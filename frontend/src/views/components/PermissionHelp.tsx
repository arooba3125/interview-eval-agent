/** How to recover after the browser blocked camera or microphone access. */
export default function PermissionHelp({ device }: { device: "microphone" | "camera" }) { // help for a blocked microphone or camera
  return ( // return what to show on screen
    <details className="help">{/* a part that can be opened */}
      <summary>How to allow {device} access</summary>{/* its title */}
      <ol>{/* the steps */}
        <li>Click the lock or {device} icon at the left of the address bar.</li>{/* first step */}
        <li>Set {device === "camera" ? "Camera" : "Microphone"} to Allow for this site.</li>{/* second step */}
        <li>If your system blocks it, check your OS privacy settings for the browser.</li>{/* third step */}
        <li>Come back here and press Try again. You may need to reload the page.</li>{/* fourth step */}
      </ol>{/* end of this ol element */}
    </details> // end of the "help" part
  ); // end of the returned result
} // end of PermissionHelp function
