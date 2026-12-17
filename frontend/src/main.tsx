import React from "react"; // load React from React, the screen-building library
import ReactDOM from "react-dom/client"; // load ReactDOM from react-dom/client
import { BrowserRouter } from "react-router-dom"; // load BrowserRouter from page navigation tools
import App from "./App"; // load App from our own "App" file
import "@fontsource/poppins/latin-400.css"; // load the file @fontsource/poppins/latin-400.css
import "@fontsource/poppins/latin-500.css"; // load the file @fontsource/poppins/latin-500.css
import "@fontsource/poppins/latin-600.css"; // load the file @fontsource/poppins/latin-600.css
import "@fontsource/poppins/latin-700.css"; // load the file @fontsource/poppins/latin-700.css
import "./styles/global.css"; // load the file ./styles/global.css

ReactDOM.createRoot(document.getElementById("root")!).render( // find the "root" element of the page and draw the app in it
  <React.StrictMode>{/* React helper that warns about mistakes during development */}
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{/* makes page addresses work, with two newer settings */}
      <App />{/* the app itself */}
    </BrowserRouter>{/* end of this BrowserRouter element */}
  </React.StrictMode>, // end of this React.StrictMode element
); // end of the ReactDOM.createRoot call
