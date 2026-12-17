import type { ReactNode } from "react"; // load the type ReactNode from React, the screen-building library

type Variant = "loading" | "empty" | "error" | "warning" | "info" | "success"; // the kinds of message

const ICON: Record<Variant, string> = { loading: "", empty: "○", error: "!", warning: "!", info: "i", success: "✓" }; // the sign of each kind

interface Props { // the inputs this component accepts
  variant: Variant; // the kind
  title: string; // the title
  children?: ReactNode; // more text
  actions?: ReactNode; // buttons
  compact?: boolean; // the small form?
} // end of Props

/** Shared loading, empty, error and notice state. Errors are announced immediately. */
export default function StatusMessage({ variant, title, children, actions, compact }: Props) { // a message box used everywhere
  const role = variant === "error" ? "alert" : variant === "loading" ? "status" : undefined; // errors are read aloud at once
  return ( // return what to show on screen
    <div className={`status status--${variant}${compact ? " status--compact" : ""}`} role={role} aria-live={role ? undefined : "polite"}>{/* the box with its colour */}
      <div className="status__icon" aria-hidden="true">{/* the place for the sign */}
        {variant === "loading" ? <span className="spinner" /> : ICON[variant]}{/* a turning circle or the sign */}
      </div>{/* end of the "status__icon" part */}
      <div className="status__body">{/* the text side */}
        <p className="status__title">{title}</p>{/* the title */}
        {children && <div className="status__text">{children}</div>}{/* more text, if there is any */}
        {actions && <div className="status__actions">{actions}</div>}{/* the buttons, if there are any */}
      </div>{/* end of the "status__body" part */}
    </div> // end of this div element
  ); // end of the returned result
} // end of StatusMessage function
