import { Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";
import AdminLogin from "./pages/AdminLogin";
import Admins from "./pages/Admins";
import AiPage from "./pages/Ai";
import AssumptionsPage from "./pages/Assumptions";
import CandidateDetail from "./pages/CandidateDetail";
import Candidates from "./pages/Candidates";
import ChangeLog from "./pages/ChangeLog";
import Feed from "./pages/Feed";
import Guide from "./pages/Guide";
import ImportPage from "./pages/Import";
import Join from "./pages/Join";
import Landing from "./pages/Landing";
import People from "./pages/People";
import ProcessMap from "./pages/ProcessMap";
import ValidationPage from "./pages/Validation";
import { useSession } from "./session";

function Shell() {
  const { me, signOut } = useSession();
  if (!me) return <p className="muted pad-page">Loading</p>;
  if (me.kind !== "admin") return <Navigate to="/admin" replace />;
  return (
    <div className="shell">
      <nav className="side" aria-label="Sections">
        <span className="brand">Org Atlas</span>
        <span className="side-label">{me.process.name}</span>
        <NavLink to="/map">Process map</NavLink>
        <NavLink to="/candidates">Automation candidates</NavLink>
        <NavLink to="/guide">Process guide</NavLink>
        <NavLink to="/validation">Checks</NavLink>
        <span className="side-label">Set up</span>
        <NavLink to="/people">People and links</NavLink>
        <NavLink to="/import">Import records</NavLink>
        <NavLink to="/assumptions">Assumptions</NavLink>
        <NavLink to="/ai">Language model</NavLink>
        <span className="side-label">Oversight</span>
        <NavLink to="/log">Change log</NavLink>
        {me.owner && <NavLink to="/admins">Administrators</NavLink>}
        <button type="button" className="side-foot" onClick={() => void signOut()}>
          Sign out {me.name}
        </button>
      </nav>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}

function Home() {
  const { me } = useSession();
  if (!me) return <p className="muted pad-page">Loading</p>;
  if (me.kind === "admin") return <Navigate to="/map" replace />;
  if (me.kind === "person") return <Navigate to="/feed" replace />;
  return <Landing />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/join/:token" element={<Join />} />
      <Route path="/feed" element={<Feed />} />
      <Route path="/admin" element={<AdminLogin />} />
      <Route element={<Shell />}>
        <Route path="/map" element={<ProcessMap />} />
        <Route path="/candidates" element={<Candidates />} />
        <Route path="/candidates/:taskId" element={<CandidateDetail />} />
        <Route path="/guide" element={<Guide />} />
        <Route path="/validation" element={<ValidationPage />} />
        <Route path="/people" element={<People />} />
        <Route path="/import" element={<ImportPage />} />
        <Route path="/assumptions" element={<AssumptionsPage />} />
        <Route path="/ai" element={<AiPage />} />
        <Route path="/log" element={<ChangeLog />} />
        <Route path="/admins" element={<Admins />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
