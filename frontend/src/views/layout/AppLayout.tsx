import { useEffect } from "react"; // load useEffect from React, the screen-building library
import { NavLink, Outlet, useLocation } from "react-router-dom"; // load NavLink, Outlet, useLocation from page navigation tools

export default function AppLayout() { // the frame around every page
  const { pathname } = useLocation(); // the address of the page now
  // Each page starts at the top. Runs after the page has moved focus to its heading.
  useEffect(() => { // run this code after the screen updates
    window.scrollTo(0, 0); // go to the top of the page
  }, [pathname]); // end of this effect; re-created or re-run when pathname changes

  return ( // return what to show on screen
    <div className="app">{/* the whole app */}
      <a className="skip-link" href="#main">{/* a link for keyboard users to jump to the content */}
        Skip to main content{/* its text */}
      </a>{/* end of the "skip-link" part */}
      <header className="app-header">{/* the top bar */}
        <div className="container app-header__inner">{/* the inner part of the bar */}
          <NavLink to="/" className="brand" aria-label="Interview Practice, home">{/* the name of the app, links to the start page */}
            <span className="brand__mark" aria-hidden="true">{/* the place for the logo */}
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">{/* the logo as a drawing */}
                <path d="M5 10v4M9.5 6v12M14 9v6M18.5 11v2" />{/* the lines of the logo */}
              </svg>{/* end of this svg element */}
            </span>{/* end of the "brand__mark" part */}
            <span className="brand__name">Interview Practice</span>{/* the name */}
          </NavLink>{/* end of the "brand" part */}
          <nav aria-label="Main">{/* the menu */}
            <ul className="nav">{/* the list of links */}
              <li>{/* one list item */}
                <NavLink to="/" end>{/* link to the start page */}
                  Home{/* its text */}
                </NavLink>{/* end of this NavLink element */}
              </li>{/* end of this li element */}
              <li>{/* one list item */}
                <NavLink to="/history">History</NavLink>{/* link to the history page */}
              </li>{/* end of this li element */}
              <li>{/* one list item */}
                <NavLink to="/setup" className="nav__cta">{/* link to the setup page */}
                  Start practising{/* its text */}
                </NavLink>{/* end of the "nav__cta" part */}
              </li>{/* end of this li element */}
            </ul>{/* end of the "nav" part */}
          </nav>{/* end of this nav element */}
        </div>{/* end of the "container" part */}
      </header>{/* end of the "app-header" part */}

      <main id="main" className="container app-main" tabIndex={-1}>{/* the place for the page content */}
        <Outlet />{/* the page that is open now is shown here */}
      </main>{/* end of the "container" part */}

      <footer className="app-footer">{/* the bottom bar */}
        <div className="container app-footer__inner">{/* the inner part of the bar */}
          <span>Interview Practice</span>{/* the name of the app */}
          <span>All analysis runs locally on this computer.</span>{/* a note about privacy */}
        </div>{/* end of the "container" part */}
      </footer>{/* end of the "app-footer" part */}
    </div> // end of the "app" part
  ); // end of the returned result
} // end of AppLayout function
