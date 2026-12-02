import { Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";
import CandidateDetail from "./pages/CandidateDetail";
import Candidates from "./pages/Candidates";
import Feed from "./pages/Feed";
import ProcessMap from "./pages/ProcessMap";

function Shell() {
  return (
    <div className="shell">
      <nav className="side" aria-label="Sections">
        <span className="brand">Org Atlas</span>
        <NavLink to="/map">Process map</NavLink>
        <NavLink to="/candidates">Automation candidates</NavLink>
        <NavLink to="/feed" className="side-foot">
          Answer questions
        </NavLink>
      </nav>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/feed" replace />} />
      <Route path="/feed" element={<Feed />} />
      <Route element={<Shell />}>
        <Route path="/map" element={<ProcessMap />} />
        <Route path="/candidates" element={<Candidates />} />
        <Route path="/candidates/:taskId" element={<CandidateDetail />} />
      </Route>
    </Routes>
  );
}
