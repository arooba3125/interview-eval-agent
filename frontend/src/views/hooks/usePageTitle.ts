import { useEffect, useRef } from "react"; // load useEffect, useRef from React, the screen-building library

/**
 * Sets the tab title and moves focus to the page heading on navigation, so
 * screen-reader and keyboard users land at the start of the new page.
 */
export function usePageTitle(title: string) { // sets the title of the page
  const headingRef = useRef<HTMLHeadingElement>(null); // a link to the heading
  useEffect(() => { // run this code after the screen updates
    document.title = `${title} · Interview Practice`; // the text in the browser tab
  }, [title]); // end of this effect; re-created or re-run when title changes
  useEffect(() => { // run this code after the screen updates
    headingRef.current?.focus({ preventScroll: false }); // go to the heading, for keyboard users
  }, []); // end of this effect; set up only once
  return headingRef; // give back the link
} // end of usePageTitle function
