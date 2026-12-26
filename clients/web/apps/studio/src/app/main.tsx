import { Button as Action } from "@studio/ui/shadcn/button";
import { Analytics, useReportBoundary } from "@studio/components/analytics";
import { BarChart3 } from "lucide-react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  NavLink,
  Navigate,
  Link,
  useLocation,
} from "react-router";
import { QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useEffect } from "react";
import { Loading, Tip } from "@studio/ui";
import { TooltipProvider } from "@studio/ui/shadcn/tooltip";
import {
  Scissors,
  Compass,
  FolderOpen,
  Bookmark,
  Layers3,
  Settings2,
  Cpu,
  ChevronRight,
  PanelLeft,
  X,
  Plus,
} from "lucide-react";
import {
  useJobs,
  useStatus,
  client,
  useEvents,
  useNotice,
  notify,
} from "@studio/core";
import { active } from "@studio/utils";
import { WorkspaceGate, NicheSwitcher } from "@studio/components/niches";
import { Home, Projects } from "@studio/components/home";
import "@fontsource-variable/inter";
import "@studio/ui/studio.css";

const System = lazy(() =>
  import("@studio/components/system").then((m) => ({ default: m.System })),
);
const Templates = lazy(() =>
  import("@studio/components/system").then((m) => ({ default: m.Templates })),
);
const Review = lazy(() =>
  import("@studio/components/review").then((m) => ({ default: m.Review })),
);
const Explore = lazy(() =>
  import("@studio/components/explore").then((m) => ({ default: m.Explore })),
);
const Editor = lazy(() =>
  import("@studio/components/editor").then((m) => ({ default: m.Editor })),
);
const links = [
  {
    section: "Studio",
    items: [
      ["/", "Create clips", Scissors],
      ["/explore", "Explore", Compass],
      ["/analytics", "Analytics", BarChart3],
    ],
  },
  {
    section: "Library",
    items: [
      ["/projects", "My projects", FolderOpen],
      ["/saved", "Saved", Bookmark],
      ["/templates", "Templates", Layers3],
    ],
  },
  {
    section: "Workspace",
    items: [["/settings", "Settings", Settings2]],
  },
] as const;

function App() {
  useEvents();
  useReportBoundary();
  const { pathname } = useLocation();
  const status = useStatus().data;
  const jobs = useJobs().data || [];
  const count = jobs.filter((j) => active(j.state)).length;
  const title = pathname.includes("/edit")
    ? "Video editor"
    : pathname.startsWith("/projects/")
      ? "Review"
      : pathname.startsWith("/settings")
        ? "Settings"
        : links
            .flatMap((x) => [...x.items])
            .find((x) => x[0] === pathname)?.[1];
  const notice = useNotice((s) => s.text);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => notify(""), 6500);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    document.body.classList.remove("menu");
    if (!location.hash) window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <>
      <aside>
        <Link to="/" className="brand">
          <svg width="34" height="36" viewBox="0 0 34 36">
            <defs>
              <linearGradient id="mark" x2="1" y2="1">
                <stop stopColor="#57e2ff" />
                <stop offset=".52" stopColor="#9a73ff" />
                <stop offset="1" stopColor="#7438eb" />
              </linearGradient>
            </defs>
            <path
              fill="url(#mark)"
              fillRule="evenodd"
              d="M3 7Q3 0 10 3L29 14Q35 18 29 22L10 33Q3 36 3 29V24L12 19V25L24 18L12 11V15L3 20Z"
            />
          </svg>
          Reel<span>Studio</span>
        </Link>
        <NicheSwitcher />
        {links.map((group) => (
          <nav key={group.section}>
            <small>{group.section}</small>
            {group.items.map(([path, title, Icon]) => (
              <NavLink end={path === "/"} key={path} to={path}>
                <Icon />
                {title}
              </NavLink>
            ))}
          </nav>
        ))}
        <Link className="device" to="/settings/system">
          <div className="row">
            <Cpu />
            M3 Pro <i className={status?.worker ? "online" : ""} />
          </div>
          <div className="meter">
            <div style={{ width: (status?.memory.percent || 0) + "%" }} />
          </div>
          <p>
            {status ? status.memory.percent + "% memory used" : "Connecting…"}
          </p>
        </Link>
      </aside>
      <main>
        <header>
          <div className="row">
            <Tip label="Toggle sidebar">
              <Action
                variant="ghost"
                aria-label="Toggle sidebar"
                onClick={() => document.body.classList.toggle("menu")}
              >
                <PanelLeft />
              </Action>
            </Tip>
            <span className="crumb">{status?.niche.name}</span>
            <ChevronRight size={14} />
            {title}
          </div>
          <div className="row">
            <Link to="/settings/queue" className="row status">
              <i className={status?.worker ? "online" : ""} />
              {status?.worker
                ? count
                  ? count + " processing"
                  : "Local engine"
                : "Worker offline"}
            </Link>
            <Link to="/projects?new=1" className="new">
              <Plus size={16} />
              New project
            </Link>
          </div>
        </header>
        <div className={pathname.includes("/edit") ? "wrap wide" : "wrap"}>
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/projects" element={<Projects />} />
              <Route path="/projects/:id" element={<Review />} />
              <Route path="/projects/:id/edit" element={<Editor />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/explore" element={<Explore />} />
              <Route path="/saved" element={<Explore saved />} />
              <Route
                path="/queue"
                element={<Navigate replace to="/settings/queue" />}
              />
              <Route path="/templates" element={<Templates />} />
              <Route
                path="/models"
                element={<Navigate replace to="/settings/connectors#models" />}
              />
              <Route path="/settings/:section?" element={<System />} />
            </Routes>
          </Suspense>
        </div>
      </main>
      {notice && (
        <div className="toast row" role="status">
          {notice}
          <Action
            variant="ghost"
            aria-label="Dismiss message"
            onClick={() => notify("")}
          >
            <X />
          </Action>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <TooltipProvider delayDuration={500}>
        <WorkspaceGate>
          <App />
        </WorkspaceGate>
      </TooltipProvider>
    </BrowserRouter>
  </QueryClientProvider>,
);
