import { Input } from "@studio/ui/shadcn/input";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import { Badge } from "@studio/ui/shadcn/badge";
import { Import, DeleteProject, Restore } from "./source";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import {
  FolderOpen,
  ArrowRight,
  ArrowUpFromLine,
  Link2,
  Play,
  MonitorPlay,
  Compass,
  Laptop,
  Scissors,
  Plus,
} from "lucide-react";
import { useData, useProjects, useJobs, send, act, notify } from "@studio/core";
import {
  Title,
  Empty,
  Modal,
  Button,
  Loading,
  Pending,
  Problem,
  Actions,
} from "@studio/ui";
import { clock, date, active, media } from "@studio/utils";
import type { Project, Source } from "@studio/types";

function Cards({ projects }: { projects: Project[] }) {
  const go = useNavigate();
  const [deleting, setDeleting] = useState<Project | null>(null);
  const jobs = useJobs().data || [];
  if (!projects.length)
    return (
      <Empty>
        <FolderOpen />
        No projects here yet.
      </Empty>
    );
  return (
    <div className="studio-grid">
      {deleting && (
        <DeleteProject p={deleting} close={() => setDeleting(null)} />
      )}
      {projects.map((p) => {
        if (p.deleted_at)
          return (
            <article className="card cardtext" key={p.id}>
              <h3>{p.title}</h3>
              <p>Deleted {date(p.deleted_at)}</p>
              <Restore p={p} />
            </article>
          );
        const job = jobs.find((j) => j.project === p.id);
        const busy = job && active(job.state);
        return (
          <article className="card project-card" key={p.id}>
            <Link to={"/projects/" + p.id}>
              <div className="thumb">
                {p.media ? (
                  <>
                    <img src={media(p.media.cover)} alt="" />
                    <span className="duration">{clock(p.media.duration)}</span>
                  </>
                ) : (
                  <MonitorPlay />
                )}
                {busy && <span className="tag busy">{job.progress}%</span>}
                <div className="hover">
                  <Play fill="currentColor" />
                </div>
              </div>
              <div className="cardtext">
                <h3>{p.title}</h3>
                <p>
                  {date(p.created)} <span>·</span>{" "}
                  {busy
                    ? job.stage
                    : p.media
                      ? p.media.width + " × " + p.media.height
                      : "Awaiting footage"}
                </p>
              </div>
            </Link>
            <Actions
              label={"Actions for " + p.title}
              items={[
                {
                  title: "Open project",
                  icon: <FolderOpen size={16} />,
                  run: () => go("/projects/" + p.id),
                },
                ...(p.media
                  ? [
                      {
                        title: "Trim manually",
                        icon: <Scissors size={16} />,
                        run: () => go("/projects/" + p.id + "/edit"),
                      },
                    ]
                  : []),
                {
                  title: p.archived ? "Restore project" : "Archive project",
                  run: () =>
                    act(async () => {
                      await send(
                        "/projects/" + p.id,
                        { archived: !p.archived },
                        "patch",
                      );
                      notify(
                        p.archived ? "Project restored" : "Moved to Archived",
                      );
                    }),
                },
                {
                  title: "Delete project",
                  danger: true,
                  run: () => setDeleting(p),
                },
              ]}
            />
          </article>
        );
      })}
    </div>
  );
}
export function Home() {
  const { data, isLoading, error, refetch } = useProjects();
  return (
    <div className="home">
      <div className="row spread workspace-heading">
        <h1>Create clips</h1>
        <Link className="textlink" to="/explore">
          <Compass size={16} /> Explore videos
        </Link>
      </div>
      <section className="composer">
        <div className="row spread composer-title">
          <h2>Source video</h2>
          <Badge variant="secondary">
            <Laptop /> Local processing
          </Badge>
        </div>
        <Import studio />
      </section>
      <div className="row spread section">
        <h2>Recent projects</h2>
        <Link className="textlink" to="/projects">
          View all <ArrowRight size={15} />
        </Link>
      </div>
      {isLoading ? (
        <Loading />
      ) : error ? (
        <Problem
          message="Unable to connect to the local studio."
          retry={refetch}
        />
      ) : (
        <Cards projects={(data || []).filter((p) => !p.archived).slice(0, 4)} />
      )}
    </div>
  );
}
export function Projects() {
  const [saving, wait] = useState(false),
    [createError, fail] = useState("");
  const [params, setParams] = useSearchParams(),
    navigate = useNavigate();
  const [title, setTitle] = useState(""),
    [query, setQuery] = useState(""),
    [view, setView] = useState("Projects");
  const { data, isLoading, error, refetch } = useData<Project[]>(
    view === "Trash" ? "/projects?trash=true" : "/projects",
  );
  if (isLoading) return <Loading message="Loading projects…" />;
  if (error) return <Problem message={error.message} retry={refetch} />;
  return (
    <>
      <Title text="My projects" sub="Your recordings, drafts and exports." />
      <div className="row filter">
        <Input
          type="search"
          placeholder="Search projects"
          aria-label="Search projects"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <ToggleGroup
          type="single"
          aria-label="Project status"
          className="segments"
          value={view}
          onValueChange={(v) => v && setView(v)}
        >
          {["Projects", "Archived", "Trash"].map((v) => (
            <ToggleGroupItem key={v} value={v}>
              {v}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      <Cards
        projects={(data || []).filter(
          (p) =>
            (view === "Trash" || p.archived === (view === "Archived")) &&
            p.title.toLowerCase().includes(query.toLowerCase()),
        )}
      />
      {params.has("new") && (
        <Modal
          title="New project"
          close={() => {
            if (!saving) {
              fail("");
              setParams({});
            }
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              wait(true);
              fail("");
              act(async () => {
                try {
                  const p = await send<Project>("/projects", {
                    title: title.trim(),
                  });
                  navigate("/projects/" + p.id);
                } catch (e) {
                  fail((e as Error).message);
                } finally {
                  wait(false);
                }
              });
            }}
          >
            <label>
              Project name
              <Input
                autoFocus
                required
                maxLength={180}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            {createError && <Problem message={createError} />}
            <Button $primary disabled={saving || !title.trim()}>
              {saving ? (
                <Pending>Creating…</Pending>
              ) : (
                <>
                  <Plus /> Create project
                </>
              )}
            </Button>
          </form>
        </Modal>
      )}
    </>
  );
}
