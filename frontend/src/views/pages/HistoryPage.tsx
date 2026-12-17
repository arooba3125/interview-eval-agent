import { Link } from "react-router-dom"; // load Link from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { useSessionHistory } from "../../viewmodels/useSessionHistory"; // load useSessionHistory from our own "useSessionHistory" file
import PracticeNext from "../components/PracticeNext"; // load PracticeNext from our own "PracticeNext" file
import ProgressSection from "../components/ProgressSection"; // load ProgressSection from our own "ProgressSection" file
import SessionCard from "../components/SessionCard"; // load SessionCard from our own "SessionCard" file
import StatusMessage from "../components/StatusMessage"; // load StatusMessage from our own "StatusMessage" file

export default function HistoryPage() { // the page with earlier sessions
  const headingRef = usePageTitle("History"); // the title of the page
  const vm = useSessionHistory(); // the data and functions of this page

  return ( // return what to show on screen
    <div className="stack-lg">{/* the page */}
      <div className="page-head">{/* the top of the page */}
        <div>{/* a box to group content */}
          <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
            History{/* the heading text */}
          </h1>{/* end of this h1 element */}
          <p className="lead">Practice sessions saved in this browser.</p>{/* a short introduction */}
        </div>{/* end of this div element */}
        {vm.totalCount > 0 && ( // are there any sessions?
          <div className="field field--inline">{/* the field for the filter */}
            <label htmlFor="role-filter" className="field__label">{/* the name of the field */}
              Filter by role{/* the text of the name */}
            </label>{/* end of the "field__label" part */}
            <select id="role-filter" className="input" value={vm.roleFilter} onChange={(e) => vm.setRoleFilter(e.target.value)}>{/* the list to choose from */}
              <option value="all">All roles</option>{/* the choice for every role */}
              {vm.roles.map((r) => ( // go through the roles
                <option key={r} value={r}>{/* one role */}
                  {r}{/* its name */}
                </option> // end of this option element
              ))}{/* end of this list */}
            </select>{/* end of the "input" part */}
          </div> // end of the "field" part
        )}{/* end of this optional part */}
      </div>{/* end of the "page-head" part */}

      {vm.totalCount === 0 ? ( // are there no sessions at all?
        <StatusMessage // show a message box
          variant="empty" // in the empty style
          title="No sessions yet" // the title of the message
          actions={ // buttons shown with the message
            <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
              Start your first interview{/* the link text */}
            </Link> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          Completed practice interviews will appear here.{/* the explanation */}
        </StatusMessage> // end of this StatusMessage element
      ) : vm.items.length === 0 ? ( // does nothing fit the filter?
        <StatusMessage variant="empty" title="No sessions match this filter" /> // say so
      ) : ( // otherwise show this
        <>{/* group of elements without an extra box */}
          <p className="visually-hidden" role="status">{/* hidden text for screen readers */}
            {vm.items.length} session{vm.items.length === 1 ? "" : "s"} shown{/* how many sessions are shown */}
          </p>{/* end of the "visually-hidden" part */}
          <PracticeNext records={vm.shown} />{/* the advice */}
          <ProgressSection points={vm.progress} />{/* the charts */}
          <h2>Sessions</h2>{/* the heading of the list */}
          <div className="session-grid">{/* the cards side by side */}
            {vm.items.map((item) => ( // go through the sessions
              <SessionCard key={item.record.session.id} item={item} onRemove={vm.remove} /> // one card
            ))}{/* end of this list */}
          </div>{/* end of the "session-grid" part */}
        </> // end of the group of elements
      )}{/* end of this part */}
    </div> // end of the "stack-lg" part
  ); // end of the returned result
} // end of HistoryPage function
