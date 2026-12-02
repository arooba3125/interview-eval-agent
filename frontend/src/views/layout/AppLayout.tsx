import { NavLink, Outlet } from "react-router-dom";

export default function AppLayout() {
  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to main content
      </a>
      <header className="app-header">
        <div className="container app-header__inner">
          <NavLink to="/" className="brand" aria-label="Interview Practice, home">
            <span className="brand__mark" aria-hidden="true">
              IP
            </span>
            <span className="brand__name">Interview Practice</span>
          </NavLink>
          <nav aria-label="Main">
            <ul className="nav">
              <li>
                <NavLink to="/" end>
                  Home
                </NavLink>
              </li>
              <li>
                <NavLink to="/setup">Practice</NavLink>
              </li>
              <li>
                <NavLink to="/history">History</NavLink>
              </li>
            </ul>
          </nav>
        </div>
      </header>

      <main id="main" className="container app-main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="app-footer">
        <div className="container app-footer__inner">
          <span>Interview Practice</span>
          <span>All analysis runs locally on this computer.</span>
        </div>
      </footer>
    </div>
  );
}
