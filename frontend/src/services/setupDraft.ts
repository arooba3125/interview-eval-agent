import type { InterviewConfig } from "../domain/types"; // load the type InterviewConfig from our own "types" file

// Carries the setup form's choices to the device-check step, and survives a reload.
const KEY = "ie.setupDraft.v1"; // the name used in the browser's storage

export const setupDraft = { // remembers the choices of the setup page
  load(): InterviewConfig | null { // read them
    try { // try the steps below and catch any error
      const raw = sessionStorage.getItem(KEY); // the saved text
      return raw ? (JSON.parse(raw) as InterviewConfig) : null; // turn it into data, or null
    } catch { // if something went wrong
      return null; // give back nothing
    } // end of the error handling
  }, // end of the load call
  save(config: InterviewConfig): void { // save them
    try { // try the steps below and catch any error
      sessionStorage.setItem(KEY, JSON.stringify(config)); // store them as text
    } catch { // if something went wrong
      /* ignore */
    } // end of the error handling
  }, // end of the save call
  clear(): void { // delete them
    try { // try the steps below and catch any error
      sessionStorage.removeItem(KEY); // remove the saved text
    } catch { // if something went wrong
      /* ignore */
    } // end of the error handling
  }, // end of the clear call
}; // end of setupDraft
