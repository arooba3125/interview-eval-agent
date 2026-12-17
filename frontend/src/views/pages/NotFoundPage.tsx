import { Link } from "react-router-dom"; // load Link from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import StatusMessage from "../components/StatusMessage"; // load StatusMessage from our own "StatusMessage" file

export default function NotFoundPage() { // the page for an unknown address
  const headingRef = usePageTitle("Page not found"); // the title of the page
  return ( // return what to show on screen
    <div className="narrow stack-lg">{/* a narrow page */}
      <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
        Page not found{/* the heading text */}
      </h1>{/* end of this h1 element */}
      <StatusMessage // show a message box
        variant="empty" // in the empty style
        title="This page does not exist" // the title of the message
        actions={ // buttons shown with the message
          <Link to="/" className="btn btn--primary">{/* a link to the start page */}
            Go home{/* the link text */}
          </Link> // end of the "btn" part
        } // end of actions
      />{/* end of this StatusMessage element */}
    </div> // end of the "narrow" part
  ); // end of the returned result
} // end of NotFoundPage function
