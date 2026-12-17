import { Route, Routes } from "react-router-dom"; // load Route, Routes from page navigation tools
import AppLayout from "./views/layout/AppLayout"; // load AppLayout from our own "AppLayout" file
import WelcomePage from "./views/pages/WelcomePage"; // load WelcomePage from our own "WelcomePage" file
import SetupPage from "./views/pages/SetupPage"; // load SetupPage from our own "SetupPage" file
import DeviceCheckPage from "./views/pages/DeviceCheckPage"; // load DeviceCheckPage from our own "DeviceCheckPage" file
import InterviewPage from "./views/pages/InterviewPage"; // load InterviewPage from our own "InterviewPage" file
import SummaryPage from "./views/pages/SummaryPage"; // load SummaryPage from our own "SummaryPage" file
import HistoryPage from "./views/pages/HistoryPage"; // load HistoryPage from our own "HistoryPage" file
import NotFoundPage from "./views/pages/NotFoundPage"; // load NotFoundPage from our own "NotFoundPage" file

export default function App() { // the main component: decides which page is shown
  return ( // return what to show on screen
    <Routes>{/* the list of all page addresses */}
      <Route element={<AppLayout />}>{/* the shared frame (header and menu) around every page */}
        <Route path="/" element={<WelcomePage />} />{/* the start page */}
        <Route path="/setup" element={<SetupPage />} />{/* the page to choose role, level and style */}
        <Route path="/setup/devices" element={<DeviceCheckPage />} />{/* the page to test microphone and camera */}
        <Route path="/interview/:sessionId" element={<InterviewPage />} />{/* the interview page of one session */}
        <Route path="/interview/:sessionId/summary" element={<SummaryPage />} />{/* the report page of one session */}
        <Route path="/history" element={<HistoryPage />} />{/* the list of earlier sessions */}
        <Route path="*" element={<NotFoundPage />} />{/* any unknown address shows "not found" */}
      </Route>{/* end of this Route element */}
    </Routes> // end of this Routes element
  ); // end of the returned result
} // end of App function
