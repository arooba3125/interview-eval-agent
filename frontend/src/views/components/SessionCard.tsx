import { Link } from "react-router-dom"; // load Link from page navigation tools
import type { SessionListItem } from "../../viewmodels/useSessionHistory"; // load the type SessionListItem from our own "useSessionHistory" file
import { interviewerNote } from "../../domain/interviewers"; // load interviewerNote from our own "interviewers" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor } from "../../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor from our own "options" file

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }); // how date and time are written

interface Props { // the inputs this component accepts
  item: SessionListItem; // the session to show
  onRemove?: (id: string) => void; // runs when it is deleted
} // end of Props

export default function SessionCard({ item, onRemove }: Props) { // a card for one earlier session
  const { record, averagePace, answered, total } = item; // the parts of the session
  const s = record.session; // short name for the session
  const inProgress = !record.completed_at; // is it not finished?
  return ( // return what to show on screen
    <article className="card session-card">{/* the card */}
      <div className="session-card__head">{/* its top row */}
        <h3 className="session-card__title">{s.job_role}</h3>{/* the job role */}
        <div className="session-card__badges">{/* the small labels */}
          {s.is_retry && <span className="badge badge--device-idle">One question</span>}{/* is it only one question? */}
          {inProgress && <span className="badge badge--progress">In progress</span>}{/* is it still running? */}
        </div>{/* end of the "session-card__badges" part */}
      </div>{/* end of the "session-card__head" part */}
      <p className="session-card__meta">{/* the line with details */}
        {labelFor(EXPERIENCE_LEVELS, s.experience_level)} · {labelFor(INTERVIEW_TYPES, s.interview_type)}{/* level and kind of interview */}
            {interviewerNote(s.interviewer)} ·{" "}{/* the interviewer style */}
        <time dateTime={record.started_at}>{dateFmt.format(new Date(record.started_at))}</time>{/* date and time */}
      </p>{/* end of the "session-card__meta" part */}
      <div className="session-card__stats">{/* the numbers */}
        <div>{/* a box to group content */}
          <span className="stat__label">Answered</span>{/* the first name */}
          <span className="stat__value">{/* the first number */}
            {answered}{/* answered questions */}
            {total ? ` of ${total}` : ""}{/* and the number of all questions */}
          </span>{/* end of the "stat__value" part */}
        </div>{/* end of this div element */}
        <div>{/* a box to group content */}
          <span className="stat__label">Average pace</span>{/* the second name */}
          <span className="stat__value">{averagePace === null ? "Not measured" : `${averagePace} wpm`}</span>{/* the average speed */}
        </div>{/* end of this div element */}
      </div>{/* end of the "session-card__stats" part */}
      <div className="btn-row btn-row--start">{/* the row of buttons */}
        {inProgress ? ( // is it not finished?
          <Link className="btn btn--primary btn--sm" to={`/interview/${s.id}`}>{/* a link to go on */}
            Resume<span className="visually-hidden"> {s.job_role} interview</span>{/* the link text */}
          </Link> // end of the "btn" part
        ) : null}{/* otherwise show nothing */}
        {answered > 0 && ( // is there an answer?
          <Link className="btn btn--secondary btn--sm" to={`/interview/${s.id}/summary`}>{/* a link to the report */}
            View report<span className="visually-hidden"> for {s.job_role} interview</span>{/* the link text */}
          </Link> // end of the "btn" part
        )}{/* end of this optional part */}
        {onRemove && ( // can it be deleted?
          <button type="button" className="btn btn--ghost btn--sm" onClick={() => onRemove(s.id)}>{/* the delete button */}
            Delete<span className="visually-hidden"> {s.job_role} session</span>{/* the button text */}
          </button> // end of the "btn" part
        )}{/* end of this optional part */}
      </div>{/* end of the "btn-row" part */}
    </article> // end of the "card" part
  ); // end of the returned result
} // end of SessionCard function
