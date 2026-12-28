import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from "react-router";
import { Account } from "./Account";
import { Activity } from "./Activity";
import { ApiError, getMe, type Me, messageOf, signedIn, signOut } from "./api";
import { Ask } from "./Ask";
import { History } from "./History";
import { Home } from "./Home";
import { HowItWorks } from "./HowItWorks";
import { Library } from "./Library";
import { Privacy } from "./Privacy";
import { SignIn } from "./SignIn";
import { useSite } from "./site";

const TITLES: Record<string, string> = {
  "/signin": "Sign in",
  "/how-it-works": "How it works",
  "/privacy": "Privacy",
  "/ask": "Ask",
  "/documents": "Documents",
  "/history": "My questions",
  "/activity": "Activity",
  "/account": "Account",
};

export function App() {
  return (
    <BrowserRouter>
      <Pages />
    </BrowserRouter>
  );
}

function Pages() {
  const site = useSite();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [active, setActive] = useState(signedIn());
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const title = TITLES[pathname];
    document.title = title ? `${title} | Healthcare RAG Assistant` : "Healthcare RAG Assistant";
    window.scrollTo(0, 0);
  }, [pathname]);

  const leave = useCallback(
    (to: string) => {
      signOut();
      setMe(null);
      setActive(false);
      navigate(to);
    },
    [navigate],
  );
  // Any page can find out that the sign-in has run out.
  const onError = useCallback(
    (problem: unknown) => {
      if (problem instanceof ApiError && problem.status === 401) leave("/signin");
    },
    [leave],
  );

  useEffect(() => {
    if (!active) return;
    let current = true;
    setError("");
    getMe()
      .then((result) => current && setMe(result))
      .catch((problem) => {
        if (!current) return;
        setError(messageOf(problem));
        onError(problem);
      });
    return () => {
      current = false;
    };
  }, [active, onError]);

  const enter = useCallback(() => {
    setActive(true);
    navigate("/ask");
  }, [navigate]);

  return (
    <Routes>
      <Route element={<Outside active={active} />}>
        <Route index element={<Home site={site} active={active} onDone={enter} />} />
        <Route path="signin" element={active ? <Navigate to="/ask" replace /> : <SignIn site={site} onDone={enter} />} />
        <Route path="how-it-works" element={<HowItWorks />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      <Route
        element={
          !active ? (
            <Navigate to="/signin" replace />
          ) : me ? (
            <Workspace me={me} onError={onError} onLeave={() => leave("/")} />
          ) : (
            <p className="loading">{error || "Loading"}</p>
          )
        }
      >
        {/* The Ask page itself lives in Workspace, so an answer is still there when you come back. */}
        <Route path="ask" element={null} />
        {me && (
          <>
            <Route path="documents" element={<Library me={me} onError={onError} />} />
            <Route path="history" element={<History onError={onError} />} />
            <Route path="account" element={<Account me={me} onLeave={() => leave("/")} onError={onError} />} />
            {me.role === "manager" && (
              <Route path="activity" element={<Activity guest={me.guest} onError={onError} />} />
            )}
          </>
        )}
        {["documents", "history", "account", "activity"].map((path) => (
          <Route key={path} path={path} element={me ? <Navigate to="/ask" replace /> : null} />
        ))}
      </Route>
    </Routes>
  );
}

function Outside({ active }: { active: boolean }) {
  return (
    <>
      <header className="bar">
        <NavLink to="/" className="brand">
          Healthcare RAG Assistant
        </NavLink>
        <nav aria-label="Main">
          <NavLink to="/how-it-works">How it works</NavLink>
          {active ? <NavLink to="/ask">Back to the app</NavLink> : <NavLink to="/signin">Sign in</NavLink>}
        </nav>
      </header>
      <Outlet />
      <footer className="foot">
        <p>A portfolio project. Not medical advice. Never enter patient information.</p>
        <NavLink to="/privacy">Privacy</NavLink>
      </footer>
    </>
  );
}

interface WorkspaceProps {
  me: Me;
  onError: (problem: unknown) => void;
  onLeave: () => void;
}

function Workspace({ me, onError, onLeave }: WorkspaceProps) {
  const { pathname } = useLocation();
  return (
    <>
      <header className="top">
        <NavLink to="/" className="brand">
          Healthcare RAG Assistant
        </NavLink>
        <nav aria-label="Main">
          <NavLink to="/ask">Ask</NavLink>
          <NavLink to="/documents">Documents</NavLink>
          <NavLink to="/history">My questions</NavLink>
          {me.role === "manager" && <NavLink to="/activity">Activity</NavLink>}
        </nav>
        <span className="who">
          <NavLink to="/account">{me.guest ? `Visiting as ${me.role}` : me.email}</NavLink>
          <button onClick={onLeave}>{me.guest ? "Leave" : "Sign out"}</button>
        </span>
      </header>
      <main>
        <div hidden={pathname !== "/ask"}>
          <Ask me={me} onError={onError} />
        </div>
        <Outlet />
      </main>
    </>
  );
}

function NotFound() {
  return (
    <main className="read">
      <h1>There is no page here</h1>
      <p>
        <NavLink to="/">Go to the front page</NavLink>
      </p>
    </main>
  );
}
