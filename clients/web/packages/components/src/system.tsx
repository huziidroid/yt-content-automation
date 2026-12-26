import { ReportConnections } from "./analytics";
import { captionThemes, CaptionSample } from "./source";
import { NicheSettings } from "./niches";
import { Card, CardTitle, CardDescription } from "@studio/ui/shadcn/card";
import { Badge } from "@studio/ui/shadcn/badge";
import { Disclosure } from "@studio/ui";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Progress } from "@studio/ui/shadcn/progress";
import { Connections } from "./providers";
import { Select } from "@studio/ui/select";
import { Link, useParams, useNavigate, useLocation } from "react-router";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@studio/ui/shadcn/tabs";
import { JobStatus, JobTime, WorkerStatus } from "./job-status";
import { ChooseUpload } from "./upload";
import { Automations, PublishingAccounts } from "./automations";
import { useEffect, useState } from "react";
import {
  LoaderCircle,
  Scissors,
  Film,
  CloudDownload,
  Eye,
  Layers,
  Search,
  ChevronDown,
  TriangleAlert,
  Download,
  RefreshCw,
  Square,
  Cpu,
  KeyRound,
  Cloud,
} from "lucide-react";
import { useData, useJobs, useStatus, act, send, notify } from "@studio/core";
import { clock, active, media, gb } from "@studio/utils";
import { Button, Title, Empty, Loading, Problem, Pending } from "@studio/ui";
import type { Job, Style } from "@studio/types";

const jobTypes: Record<string, [string, typeof Film]> = {
  clip: ["Clipping", Scissors],
  export: ["Export", Film],
  preview: ["Preview", Eye],
  download: ["Download", CloudDownload],
  external: ["External model", Layers],
};
export function JobRow({ job: j }: { job: Job }) {
  const [open, setOpen] = useState(false);
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  const history = useData<{ created: string; message: string; id: string }[]>(
    open ? "/jobs/" + j.id + "/history" : "",
    open && active(j.state) ? 3000 : undefined,
  );
  async function command(action: string) {
    wait(true);
    fail("");
    try {
      const result = await send<Job>("/jobs/" + j.id + "/" + action);
      if (action === "cancel") notify("Job cancelled");
      else if (result.state === "queued") notify("Retry queued");
      else if (result.state === "running") notify("Retry already running");
      else if (result.state === "done") notify("This retry already completed");
      else
        fail("This retry already ended. Open the latest attempt to retry it.");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const [kind, Icon] = jobTypes[j.kind] ?? [j.kind, Layers];
  const review = j.result?.review;
  const canChange =
    j.retryable !== false &&
    j.state !== "done" &&
    !(
      j.kind === "external" &&
      (j.state === "failed" ||
        j.state === "cancelled" ||
        (active(j.state) && j.progress >= 25))
    );
  return (
    <Card className="panel job">
      <div className="task-row">
        <span className={"task-icon " + j.kind}>
          <Icon />
        </span>
        <div className="task-name">
          <Link to={"/projects/" + j.project}>{j.title || kind}</Link>
          <small>
            {kind} · {active(j.state) && j.stage && <>{j.stage} · </>}
            <JobTime date={j.created} />
          </small>
        </div>
        <div className="row actions">
          <JobStatus state={j.state} />
          <Action
            variant="ghost"
            size="sm"
            className={review?.notes.length ? "review-notes" : "textlink"}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? (
              "Hide details"
            ) : review?.notes.length ? (
              <>
                <TriangleAlert />
                {review.notes.length}{" "}
                {review.notes.length === 1 ? "note" : "notes"}
              </>
            ) : (
              "Details"
            )}
            <ChevronDown />
          </Action>
          {canChange &&
            (busy ? (
              <Pending>Updating…</Pending>
            ) : active(j.state) ? (
              <Action
                variant="outline"
                size="sm"
                onClick={() => command("cancel")}
              >
                <Square />
                Cancel
              </Action>
            ) : (
              <Action
                variant="outline"
                size="sm"
                onClick={() => command("retry")}
              >
                <RefreshCw />
                Retry
              </Action>
            ))}
          {j.result?.video && (
            <>
              <a
                className="new"
                download
                href={media(j.result.video) + "&download=true"}
              >
                <Download size={16} />
                MP4
              </a>
              {j.result.subtitles && (
                <a
                  className="new"
                  download
                  href={media(j.result.subtitles) + "&download=true"}
                >
                  SRT
                </a>
              )}
            </>
          )}
        </div>
      </div>
      {active(j.state) && (
        <div className="row task-progress">
          <Progress aria-label={j.stage} value={j.progress} max={100} />
          {j.progress}%
        </div>
      )}
      {error && <Problem message={error} />}
      {j.result?.shot && (
        <Link className="textlink" to={"/projects/" + j.result.shot}>
          Open generated shot →
        </Link>
      )}
      {j.result?.draft && (
        <Link
          className="textlink"
          to={"/projects/" + j.project + "/edit?draft=" + j.result.draft}
        >
          Gemini pick · {j.result.reason} →
        </Link>
      )}
      {j.error && <Problem message={j.error} />}
      {open && (
        <div className="task-history">
          {review && (
            <>
              <strong>Export review · {review.frames} frames checked</strong>
              {review.notes.length ? (
                review.notes.map((note) => <p key={note}>{note}</p>)
              ) : (
                <p>No issues flagged.</p>
              )}
            </>
          )}
          <strong>Job history</strong>
          {history.isLoading && <Pending>Loading history…</Pending>}
          {history.error && (
            <Problem
              message="Could not load history."
              retry={history.refetch}
            />
          )}
          {history.data?.length === 0 && <p>No history yet.</p>}
          {history.data?.map((h) => (
            <p key={h.id}>
              <time dateTime={h.created}>
                {new Date(h.created).toLocaleTimeString()}
              </time>{" "}
              {h.message}
            </p>
          ))}
        </div>
      )}
    </Card>
  );
}
export function Queue() {
  const { data, isLoading, error, refetch } = useJobs();
  const [filter, setFilter] = useState("All");
  const [query, search] = useState("");
  const status = useStatus();
  const states = ["All", "Active", "Completed", "Failed", "Cancelled"];
  if (isLoading) return <Loading message="Loading queue…" />;
  if (error)
    return (
      <Problem
        message="Queue unavailable. Check the local API."
        retry={refetch}
      />
    );
  const matches = (j: Job, f: string) =>
    f === "All" ||
    (f === "Active"
      ? active(j.state)
      : j.state === (f === "Completed" ? "done" : f.toLowerCase()));
  const term = query.trim().toLowerCase();
  const results = (data || []).filter(
    (j) =>
      !term ||
      [j.title, j.kind, j.stage, jobTypes[j.kind]?.[0]]
        .join(" ")
        .toLowerCase()
        .includes(term),
  );
  const jobs = results
    .filter((j) => matches(j, filter))
    .sort((a, b) => Number(active(b.state)) - Number(active(a.state)));
  return (
    <>
      <div className="row spread queue-heading">
        <h2>Processing queue</h2>
        <WorkerStatus online={!!status.data?.worker} />
      </div>
      {!status.data?.worker && (
        <Problem message="Start the local worker to process queued jobs." />
      )}
      <div className="row spread queue-toolbar">
        <ToggleGroup
          type="single"
          aria-label="Job status"
          className="segments queue-filters"
          value={filter}
          onValueChange={(f) => f && setFilter(f)}
        >
          {states.map((f) => (
            <ToggleGroupItem value={f} key={f}>
              {f} <span>{results.filter((j) => matches(j, f)).length}</span>
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <div className="queue-search">
          <Search size={16} />
          <Input
            type="search"
            aria-label="Search jobs"
            placeholder="Search jobs…"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </div>
      </div>
      {!data?.length ? (
        <Empty>Downloads, previews and exports will appear here.</Empty>
      ) : jobs.length ? (
        <div className="job-list">
          {jobs.map((j) => (
            <JobRow key={j.id} job={j} />
          ))}
        </div>
      ) : (
        <Empty>
          No jobs match this view.{" "}
          <Action
            variant="ghost"
            className="textlink"
            onClick={() => {
              setFilter("All");
              search("");
            }}
          >
            Clear filters
          </Action>
        </Empty>
      )}
    </>
  );
}
export function System() {
  const { section = "connectors" } = useParams();
  const navigate = useNavigate();
  const { data: s, error, refetch } = useStatus();
  const ready = !!s;
  const { hash } = useLocation();
  const [tool, setTool] = useState(hash);
  function disclosure(anchor: string) {
    return {
      open: tool === anchor,
      onOpenChange: (open: boolean) => setTool(open ? anchor : ""),
    };
  }
  const [flow, pickFlow] = useState("");
  const sections = [
    "Niche",
    "Connectors",
    "Automations",
    "Project",
    "System",
    "Queue",
  ];
  useEffect(() => {
    if (!ready || section !== "connectors") return;
    if (!["#models", "#youtube", "#external", "#reports"].includes(hash))
      return;
    setTool(hash);
    const frame = requestAnimationFrame(() =>
      document.getElementById(hash.slice(1))?.focus(),
    );
    return () => cancelAnimationFrame(frame);
  }, [section, ready, hash]);
  if (error)
    return (
      <Problem
        message="Cannot reach the local API. Check that it is running."
        retry={refetch}
      />
    );
  if (!s) return <Loading />;
  function change(key: string, value: string) {
    act(async () => {
      await send("/settings", { ...s?.settings, [key]: value }, "put");
      notify("Preferences saved");
    });
  }
  return (
    <>
      <Title
        text="Settings"
        sub="Manage your accounts, publishing and local workspace."
      />
      <Tabs
        value={section}
        onValueChange={(name) => navigate("/settings/" + name)}
        className="settings-hub"
      >
        <TabsList aria-label="Settings sections">
          {sections.map((name) => (
            <TabsTrigger key={name} value={name.toLowerCase()}>
              {name}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="niche">
          <NicheSettings niche={s.niche} />
        </TabsContent>
        <TabsContent value="project">
          <Card className="panel preferences">
            <CardTitle>New project defaults</CardTitle>
            <div className="formrow">
              <Select
                label="Aspect ratio"
                value={s.settings.ratio || "9:16"}
                items={["9:16", "4:5", "1:1"]}
                onChange={(v) => change("ratio", v)}
              />
              <Select
                label="Spoken language"
                value={
                  s.settings.language || s.niche.profile.language || "auto"
                }
                items={languages}
                onChange={(v) => change("language", v)}
              />
              <Select
                label="Target length"
                value={s.settings.length || "60"}
                items={["15", "20", "30", "45", "60", "90"].map((v) => [
                  v,
                  v + " seconds",
                ])}
                onChange={(v) => change("length", v)}
              />
              <Select
                label="Clip count"
                value={s.settings.limit || "3"}
                items={["1", "3", "5", "10"].map((v) => [v, "Up to " + v])}
                onChange={(v) => change("limit", v)}
              />
              <Select
                label="Caption style"
                value={s.settings.theme || "classic"}
                items={captionThemes}
                onChange={(v) => change("theme", v)}
              />
            </div>
            <p>
              These defaults apply to new clips. Existing projects keep their
              last settings.
            </p>
          </Card>
        </TabsContent>
        <TabsContent value="automations">
          <Automations choose={pickFlow} />
          {flow && <ChooseUpload mode={flow} close={() => pickFlow("")} />}
        </TabsContent>
        <TabsContent value="queue">
          <Queue />
        </TabsContent>
        <TabsContent value="connectors" className="connections-page">
          <PublishingAccounts />
          <ReportConnections />
          <section className="connection-tools">
            <h2 className="group-heading">Tools on this Mac</h2>
            <p>
              These tools are shared across niches. You can create clips locally
              without connecting a paid service.
            </p>
            <div className="connector-folds">
              <Disclosure
                {...disclosure("#youtube")}
                title={
                  <span className="tool-name">
                    <KeyRound />
                    <span>
                      YouTube Data API
                      <small>
                        Search public videos and regional charts in Explore.
                      </small>
                    </span>
                    <Badge
                      variant="outline"
                      className={s.youtube ? "ready" : ""}
                    >
                      {s.youtube ? "Configured" : "Set up"}
                    </Badge>
                  </span>
                }
              >
                <YoutubeSettings connected={s.youtube} />
              </Disclosure>
              <div id="models" tabIndex={-1}>
                <Disclosure
                  {...disclosure("#models")}
                  title={
                    <span className="tool-name">
                      <Cpu />
                      <span>
                        Local models
                        <small>
                          Check which models handle speech, framing and story
                          selection.
                        </small>
                      </span>
                      <Badge variant="outline">
                        {
                          [
                            s.editorial,
                            s.vision,
                            s.studioVision,
                            s.model,
                            s.hindi,
                            s.speaker,
                          ].filter(Boolean).length
                        }{" "}
                        of 6 ready
                      </Badge>
                    </span>
                  }
                >
                  <div className="model-grid">
                    {[
                      [
                        "Story selection",
                        "Qwen3 4B",
                        s.editorial,
                        "Checks the setup, opening and payoff.",
                      ],
                      [
                        "Visual analysis",
                        "SmolVLM 500M",
                        s.vision,
                        "Compares selected frames around the action.",
                      ],
                      [
                        "Studio scene analysis",
                        "Qwen3 VL 2B",
                        s.studioVision,
                        "Optional. Studio uses this model to review three frames per moment.",
                      ],
                      [
                        "Speech recognition",
                        "Whisper Small",
                        s.model,
                        "Multilingual captions from the original audio.",
                      ],
                      [
                        "Hindi & Hinglish",
                        "Qwen3 ASR 1.7B",
                        s.hindi,
                        "Speech recognition with custom names and terms.",
                      ],
                      [
                        "Speaker detection",
                        "Light-ASD",
                        s.speaker,
                        "Compares faces and audio to follow the speaker.",
                      ],
                    ].map(([title, name, ready, detail]) => (
                      <Card key={String(title)} className="model-card">
                        <div className="row spread">
                          <CardTitle>{title}</CardTitle>
                          <Badge
                            variant="outline"
                            className={ready ? "ready" : "attention"}
                          >
                            {ready ? "Ready" : "Not installed"}
                          </Badge>
                        </div>
                        <strong>{name}</strong>
                        <CardDescription>{detail}</CardDescription>
                      </Card>
                    ))}
                  </div>
                </Disclosure>
              </div>
              <div id="external" tabIndex={-1}>
                <Disclosure
                  {...disclosure("#external")}
                  title={
                    <span className="tool-name">
                      <Cloud />
                      <span>
                        External models and spending
                        <small>
                          Connect Google or fal and set a limit for requests you
                          approve.
                        </small>
                      </span>
                      <Badge variant="outline">Optional</Badge>
                    </span>
                  }
                >
                  <Connections />
                </Disclosure>
              </div>
            </div>
          </section>
        </TabsContent>
        <TabsContent value="system">
          <h2 className="group-heading">System resources</h2>
          <Card className="panel resource">
            <h2 className="row">
              <Cpu />
              Apple M3 Pro
            </h2>
            <p>
              {gb(s.memory.available)} available of {gb(s.memory.total)} unified
              memory · {s.worker ? "Worker connected" : "Worker offline"} ·
              FFmpeg {s.ffmpeg ? "ready" : "missing"}
            </p>
            <Progress
              aria-label="Memory usage"
              max={100}
              value={s.memory.percent}
            />
          </Card>
          <Card className="panel resource">
            <h2>Media storage</h2>
            <p>{gb(s.free)} free · Original videos are preserved</p>
            <code>{s.storage}</code>
          </Card>
        </TabsContent>
      </Tabs>
    </>
  );
}
function YoutubeSettings({ connected }: { connected: boolean }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [verified, setVerified] = useState(false);
  const [replacement, replaceKey] = useState(false);
  useEffect(() => {
    if (location.hash === "#youtube")
      document.getElementById("youtube")?.scrollIntoView();
  }, []);
  return (
    <form
      className="panel"
      tabIndex={-1}
      id="youtube"
      onSubmit={async (e) => {
        e.preventDefault();
        const input = e.currentTarget.elements.namedItem(
          "youtubeKey",
        ) as HTMLInputElement;
        setPending(true);
        setError("");
        setVerified(false);
        try {
          await send("/explore/connect", { key: input.value.trim() });
          input.value = "";
          replaceKey(false);
          setVerified(true);
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setPending(false);
        }
      }}
    >
      <div className="row spread">
        <h2>YouTube Data API</h2>
        <span className="tag">{connected ? "Configured" : "Disconnected"}</span>
      </div>
      <p>
        This key is for Explore. To publish or read private reports, use the
        account controls above.
      </p>
      <label>
        {connected ? "Replacement key (optional)" : "YouTube API key"}
        <Input
          name="youtubeKey"
          type="password"
          autoComplete="off"
          required={!connected}
          disabled={pending}
          onChange={(e) => {
            replaceKey(!!e.target.value.trim());
            setVerified(false);
            setError("");
          }}
          placeholder={
            connected
              ? "Leave blank to test the current key"
              : "Paste a key restricted to YouTube Data API v3"
          }
        />
      </label>
      <p>
        Testing checks access without changing your key. A verified replacement
        updates the local .env file for every niche.
      </p>
      {error && <Problem message={error} />}
      <div className="row">
        <Button $primary disabled={pending}>
          {pending ? (
            <>
              <LoaderCircle className="spin" size={16} />
              Checking YouTube…
            </>
          ) : connected ? (
            replacement ? (
              "Verify and replace key"
            ) : (
              "Test connection"
            )
          ) : (
            "Verify and connect"
          )}
        </Button>
        {verified && (
          <span role="status" className="green">
            Connection verified
          </span>
        )}
        {connected && (
          <Link className="textlink" to="/explore">
            Explore videos →
          </Link>
        )}
      </div>
    </form>
  );
}

export const languages: [string, string][] = [
  ["auto", "Detect automatically"],
  ["en", "English"],
  ["hi", "Hindi"],
  ["off", "Visuals and sound only"],
];
export type Preset = { name: string; id: string; style: Style };
export function Templates() {
  const status = useStatus().data;
  const [busy, setBusy] = useState("");
  const [issue, fail] = useState("");
  async function useStyle(theme: string, motion: string) {
    fail("");
    setBusy(theme);
    try {
      await send("/settings", { ...status!.settings, theme, motion }, "put");
      notify("Caption style saved for new projects");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  const {
    data: list,
    error,
    isLoading,
    refetch,
  } = useData<Preset[]>("/templates");
  if (isLoading) return <Loading message="Loading templates…" />;
  if (error) return <Problem message={error.message} retry={refetch} />;
  return (
    <>
      <Title
        text="Templates"
        sub="Save layout and caption settings in the editor, then reuse them on another clip."
      />
      <h2 className="group-heading">Caption styles</h2>
      {issue && <Problem message={issue} />}
      <div className="model-grid">
        {captionThemes.map(([theme, name]) => {
          const motion =
            theme === "newsroom" || theme === "editorial"
              ? "reveal"
              : theme === "impact" || theme === "spotlight"
                ? "pulse"
                : "pop";
          const applied = (status?.settings.theme || "classic") === theme;
          return (
            <Card key={theme} className="model-card">
              <CaptionSample theme={theme} motion={motion} />
              <div className="row spread">
                <CardTitle>{name.split(" · ")[0]}</CardTitle>
                <Badge variant="secondary">{motion}</Badge>
              </div>
              <CardDescription>
                {theme === "spotlight"
                  ? "One word at a time"
                  : theme === "newsroom"
                    ? "Three words per group"
                    : "Up to five words per group"}
              </CardDescription>
              <Button
                disabled={!status || applied || !!busy}
                onClick={() => useStyle(theme, motion)}
              >
                {busy === theme ? (
                  <Pending>Saving…</Pending>
                ) : applied ? (
                  "Current default"
                ) : (
                  "Set as default"
                )}
              </Button>
            </Card>
          );
        })}
      </div>
      <h2 className="group-heading">Your templates</h2>
      {list?.length ? (
        list.map((p) => (
          <div className="panel" key={p.id}>
            <h2>{p.name}</h2>
            <p>
              {p.style.ratio} · {p.style.layout} · Captions {p.style.captions}
            </p>
          </div>
        ))
      ) : (
        <Card className="panel resource">
          <CardTitle>No saved templates yet</CardTitle>
          <CardDescription>
            Open a clip and choose Save as template in the inspector to reuse
            its framing, captions and layout.
          </CardDescription>
          <Link className="textlink" to="/projects">
            Choose a project →
          </Link>
        </Card>
      )}
    </>
  );
}
