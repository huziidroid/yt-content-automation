import { captionThemes, CaptionSample } from "./source";
import { ChannelSettings } from "./analytics";
import { Card, CardTitle, CardDescription } from "@studio/ui/shadcn/card";
import { Badge } from "@studio/ui/shadcn/badge";
import { Disclosure } from "@studio/ui";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Progress } from "@studio/ui/shadcn/progress";
import { Connections } from "./providers";
import { Select } from "@studio/ui/select";
import { Link } from "react-router";
import { useEffect, useState } from "react";
import {
  LoaderCircle,
  CheckCircle2,
  Download,
  RefreshCw,
  Square,
  Cpu,
} from "lucide-react";
import { useData, useJobs, useStatus, act, send, notify } from "@studio/core";
import { clock, active, media, gb } from "@studio/utils";
import { Button, Title, Empty, Loading, Problem, Pending } from "@studio/ui";
import type { Job, Style } from "@studio/types";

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
      await send("/jobs/" + j.id + "/" + action);
      notify(action === "retry" ? "Retry queued" : "Job cancelled");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Card className="panel job">
      <div className="row spread">
        <div>
          <Link to={"/projects/" + j.project}>
            <h3>{j.title || j.kind}</h3>
          </Link>
          <p>
            {j.kind} · {j.stage} · {new Date(j.created).toLocaleString()}
          </p>
        </div>
        <div className="row actions">
          <Action
            variant="ghost"
            className="textlink"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? "Hide" : "Details"}
          </Action>
          {j.retryable === false ? null : j.kind === "external" &&
            (j.state === "failed" ||
              j.state === "cancelled" ||
              (active(j.state) && j.progress >= 25)) ? null : busy ? (
            <Pending>Updating…</Pending>
          ) : active(j.state) ? (
            <Button onClick={() => command("cancel")}>
              <Square size={14} />
              Cancel
            </Button>
          ) : j.state === "done" ? (
            <CheckCircle2 className="green" />
          ) : (
            <Button onClick={() => command("retry")}>
              <RefreshCw size={15} />
              Retry
            </Button>
          )}
          {j.result?.video && (
            <>
              <a
                className="new"
                download
                href={media(j.result.video) + "?download=true"}
              >
                <Download size={16} />
                MP4
              </a>
              {j.result.subtitles && (
                <a
                  className="new"
                  download
                  href={media(j.result.subtitles) + "?download=true"}
                >
                  SRT
                </a>
              )}
            </>
          )}
        </div>
      </div>
      {active(j.state) && (
        <div className="row">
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
      {open && history.isLoading && <Pending>Loading history…</Pending>}
      {open && history.error && (
        <Problem message="Could not load history." retry={history.refetch} />
      )}
      {open &&
        history.data?.map((h) => (
          <p key={h.id}>
            {new Date(h.created).toLocaleTimeString()} · {h.message}
          </p>
        ))}
    </Card>
  );
}
export function Queue() {
  const { data, isLoading, error, refetch } = useJobs();
  const [filter, setFilter] = useState("All");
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
  const jobs = (data || []).filter((j) => matches(j, filter));
  return (
    <>
      <Title
        text="Processing queue"
        sub="Jobs continue locally when you close this tab."
      />
      <ToggleGroup
        type="single"
        aria-label="Job status"
        className="segments queue-filters"
        value={filter}
        onValueChange={(f) => f && setFilter(f)}
      >
        {states.map((f) => (
          <ToggleGroupItem value={f} key={f}>
            {f} · {data?.filter((j) => matches(j, f)).length}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      {jobs.length ? (
        jobs.map((j) => <JobRow key={j.id} job={j} />)
      ) : (
        <Empty>No recent jobs in this view.</Empty>
      )}
    </>
  );
}
export function System({ models = false }: { models?: boolean }) {
  const { data: s, error, refetch } = useStatus();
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
        text={models ? "Models" : "Settings"}
        sub={
          models
            ? "On-device processing and system resources."
            : "Workspace preferences for new projects."
        }
      />
      {!models && (
        <Card className="panel preferences">
          <CardTitle>New project defaults</CardTitle>
          <div className="formrow">
            <Select
              label="Aspect ratio"
              value={s.settings.ratio || "9:16"}
              items={["9:16", "4:5"]}
              onChange={(v) => change("ratio", v)}
            />
            <Select
              label="Spoken language"
              value={s.settings.language || "auto"}
              items={languages}
              onChange={(v) => change("language", v)}
            />
          </div>
        </Card>
      )}
      {models && (
        <>
          <h2 className="group-heading">On this Mac</h2>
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
              [
                "Video processing",
                "FFmpeg",
                s.ffmpeg,
                "Builds previews and exports on this Mac.",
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
          <Disclosure
            title="External models and spending"
            className="run-config"
          >
            <Connections />
          </Disclosure>
        </>
      )}
      {!models && (
        <>
          <YoutubeSettings connected={s.youtube} />
          <ChannelSettings />
        </>
      )}
      <h2 className="group-heading">System resources</h2>
      <Card className="panel resource">
        <h2 className="row">
          <Cpu />
          Apple M3 Pro
        </h2>
        <p>
          {gb(s.memory.available)} available of {gb(s.memory.total)} unified
          memory · {s.worker ? "Worker connected" : "Worker offline"} · FFmpeg{" "}
          {s.ffmpeg ? "ready" : "missing"}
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
      <p>Search public videos and load charts. Recordings stay on this Mac.</p>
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
      <p>Verified keys are saved in your private Application Support folder.</p>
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
