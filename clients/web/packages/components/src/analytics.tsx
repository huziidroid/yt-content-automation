import {
  lazy,
  Suspense,
  type ComponentProps,
  useEffect,
  useState,
  useRef,
} from "react";
import { Link, Navigate, useSearchParams } from "react-router";
import {
  BarChart3,
  ChartNoAxesCombined,
  ChevronRight,
  Clock3,
  RefreshCw,
  LockKeyhole,
  SlidersHorizontal,
  SquarePlay,
  Camera,
  CircleHelp,
  ArrowUpRight,
  Pause,
  Play,
  Trash2,
  Ellipsis,
  ShieldOff,
  Unplug,
  CheckCircle2,
  Circle,
  ArrowRight,
  Settings2,
} from "lucide-react";
import {
  client,
  notify,
  send,
  useData,
  useStatus,
  useProjects,
} from "@studio/core";
import { activeNiche, media } from "@studio/utils";
import {
  Button,
  Modal,
  Pending,
  Problem,
  Loading,
  Disclosure,
} from "@studio/ui";
import { Button as Action } from "@studio/ui/shadcn/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@studio/ui/shadcn/tooltip";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@studio/ui/shadcn/dropdown-menu";
import { Input } from "@studio/ui/shadcn/input";
import { Badge } from "@studio/ui/shadcn/badge";
import { Card, CardTitle, CardDescription } from "@studio/ui/shadcn/card";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@studio/ui/shadcn/tabs";
import { Switch } from "@studio/ui/shadcn/switch";
import { Select } from "@studio/ui/select";

const LazyChart = lazy(() =>
  import("./report-charts").catch(() => ({
    default: () => (
      <p className="hint">
        Chart unavailable. Open the list below for exact values.
      </p>
    ),
  })),
);
function Chart(props: ComponentProps<typeof LazyChart>) {
  return (
    <Suspense fallback={<Loading message="Loading chart…" />}>
      <LazyChart {...props} />
    </Suspense>
  );
}
const accent = { youtube: "#ff818c", instagram: "#e492fc" };

type Account = {
  id: string;
  platform: "youtube" | "instagram";
  name: string;
  status: string;
  enabled: boolean;
  checked?: string;
  syncing: boolean;
  generation: string;
  watchAllowed?: boolean;
  feedback?: { minimum: number; recordings: number; active: boolean };
};
type Metrics = Record<string, number | string | number[][] | undefined>;
type Post = {
  id: string;
  job: string;
  title: string;
  account: string;
  created: string;
  published?: string;
  observed?: string;
  status: string;
  metrics?: Metrics;
  editorial: Record<string, string | number>;
};
type Report = Post & {
  caption: string;
  project: string;
  coverConfirmed: boolean;
  video?: string;
  reports: { observed: string; metrics: Metrics; window: string }[];
};
type Rule = { account: string | null; genre: string; code: string };
type Dashboard = {
  accounts: Account[];
  posts: Post[];
  pairs: { youtube: Post; instagram: Post }[];
  more: boolean;
  rules: Rule[];
};
const platform = { youtube: "YouTube", instagram: "Instagram" };
const when = (value?: string) =>
  value
    ? new Date(value).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "Waiting for data";
const formats = [
  "Auto",
  "Gaming",
  "Challenge",
  "Commentary",
  "Interview",
  "Podcast",
  "Comedy",
  "Sport",
  "Demonstration",
];
const choices = [
  [
    "action",
    "Open on the action",
    "Favor an immediate threat or decisive play.",
  ],
  [
    "resolve",
    "Finish the story",
    "Prefer a visible outcome or reaction in the second half.",
  ],
  [
    "demo",
    "Show the demonstration",
    "Prioritize clips that introduce the technology and explain it.",
  ],
  [
    "context",
    "Explain the stakes",
    "Prefer an opening question or explanation.",
  ],
  ["short", "Keep it concise", "Favor complete clips under 30 seconds."],
];
const states: Record<string, string> = {
  off: "Off",
  ready: "Connected",
  paused: "Paused",
  reconnect: "Reconnect required",
  retry: "Retry scheduled",
  authorizing: "Waiting for consent",
  private: "Private or unlisted",
  pending: "Awaiting verification",
  processing: "Processing",
  unavailable: "Unavailable",
  verified: "Verified",
};
const channel = "studio-reports-" + activeNiche;
const tabId = crypto.randomUUID();
function purge() {
  void client.cancelQueries({
    predicate: (q) => String(q.queryKey[0]).startsWith("/analytics"),
  });
  client.removeQueries({
    predicate: (q) => String(q.queryKey[0]).startsWith("/analytics"),
  });
  void client.invalidateQueries();
}
export function broadcastReports() {
  const c = new BroadcastChannel(channel);
  purge();
  c.postMessage(tabId);
  c.close();
}
export function useReportBoundary() {
  useEffect(() => {
    const c = new BroadcastChannel(channel);
    c.onmessage = (event) => {
      if (event.data === tabId) return;
      purge();
      if (
        location.pathname.startsWith("/analytics") ||
        location.pathname.endsWith("/connectors")
      )
        location.reload();
    };
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) location.reload();
    };
    window.addEventListener("pageshow", restore);
    return () => {
      c.close();
      window.removeEventListener("pageshow", restore);
    };
  }, []);
}
function Help({ label, children }: { label: string; children: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger asChild>
        <button
          type="button"
          className="report-help"
          aria-label={"About " + label}
          onClick={(e) => {
            e.preventDefault();
            setOpen(true);
          }}
        >
          <CircleHelp size={15} />
        </button>
      </TooltipTrigger>
      <TooltipContent
        sideOffset={6}
        collisionPadding={16}
        className="studio-help"
      >
        {children}
      </TooltipContent>
    </Tooltip>
  );
}

function ReportStatus({ item }: { item: Account }) {
  return (
    <Badge variant="outline" className={"report-state " + item.status}>
      <i />
      {states[item.status]}
    </Badge>
  );
}

function reportHint(a: Account) {
  switch (a.status) {
    case "paused":
      return "Reports are hidden and updates are paused. Resume to see available data again.";
    case "authorizing":
      return "Finish sign-in in your browser. If you closed it, wait up to four minutes before trying again.";
    case "reconnect":
      return "Sign in again with this account and allow access to its reports.";
    case "retry":
      return "The last check failed. Studio will retry automatically.";
    case "ready":
      return "Studio checks published clips automatically. Pause to hide reports and stop updates.";
    default:
      return "Sign in with this account to read performance for clips published through Studio.";
  }
}

function AccountLabel({ item }: { item: Account }) {
  const Icon = item.platform === "youtube" ? SquarePlay : Camera;
  return (
    <div className="row account-label">
      <Icon
        size={19}
        color={item.platform === "youtube" ? "#ff7881" : "#fa91d2"}
      />
      <strong>{item.name}</strong>
      <Badge variant="outline">{platform[item.platform]}</Badge>
    </div>
  );
}
export function ReportConnections() {
  const data = useData<Pick<Dashboard, "accounts">>(
    "/analytics?connections_only=true",
    5000,
  );
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState<{ item: Account; mode: string }>();
  const [error, setError] = useState("");
  async function run(item: Account, mode: string) {
    setBusy(item.id);
    setError("");
    try {
      const result = await send<{ url?: string; revoked?: boolean }>(
        "/analytics/accounts/" + item.id + "/" + mode,
      );
      if (result.url) {
        const url = new URL(result.url);
        if (
          url.protocol !== "https:" ||
          url.hostname !==
            (item.platform === "youtube"
              ? "accounts.google.com"
              : "www.facebook.com")
        )
          throw Error("Unexpected authorization address.");
        window.location.assign(url.href);
        return;
      }
      broadcastReports();
      setConfirm(undefined);
      if (mode === "revoke" && !result.revoked)
        setError(
          "Local reports cleared. Check Google account permissions to finish revoking access.",
        );
      else
        notify(
          item.name +
            (mode === "pause"
              ? " reports paused"
              : mode === "resume"
                ? " reports resumed"
                : mode === "revoke"
                  ? " access revoked and reports cleared"
                  : " local reports cleared"),
        );
      await data.refetch();
    } catch (e) {
      setError((e as Error).message);
      setConfirm(undefined);
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <section className="connector-reports" id="reports" tabIndex={-1}>
        <h2 className="group-heading">
          Analytics access{" "}
          <Help label="analytics access">
            Reporting uses a separate sign-in. Enabling it won’t publish clips
            or change rankings. Studio keeps reports on this Mac for up to 30
            days between checks.
          </Help>
        </h2>
        <p>
          Reports require separate permission. Studio keeps them on this Mac for
          up to 30 days between checks. Use the account menu to clear local
          reports and stop updates.
        </p>
        {data.error ? (
          <Problem
            message={data.error.message}
            retry={() => void data.refetch()}
          />
        ) : !data.data ? (
          <Loading message="Checking analytics access…" />
        ) : null}
        {error && <Problem message={error} />}
        {!data.error && data.data?.accounts.length === 0 && (
          <Card className="report-connect">
            <p>
              Connect YouTube or Instagram above first. You can then enable
              reports here.
            </p>
          </Card>
        )}
        {!data.error &&
          data.data?.accounts.map((a) => (
            <Card
              key={a.id}
              className="report-connect flex-row flex-wrap items-center justify-between"
            >
              <div>
                <div className="row account-label">
                  <AccountLabel item={a} />
                  <ReportStatus item={a} />
                </div>
                <CardDescription>{reportHint(a)}</CardDescription>
              </div>
              <div className="access-actions">
                {a.enabled ? (
                  <>
                    <Action variant="outline" asChild>
                      <Link to={"/analytics?account=" + a.id}>
                        <BarChart3 />
                        View analytics
                      </Link>
                    </Action>
                    <Action
                      variant="ghost"
                      disabled={!!busy}
                      onClick={() => run(a, "pause")}
                    >
                      {busy === a.id && !confirm ? (
                        <Pending>Pausing…</Pending>
                      ) : (
                        <>
                          <Pause />
                          Pause
                        </>
                      )}
                    </Action>
                  </>
                ) : (
                  <Button
                    $primary
                    disabled={!!busy || a.status === "authorizing"}
                    onClick={() =>
                      run(a, a.status === "paused" ? "resume" : "enable")
                    }
                  >
                    {busy === a.id && !confirm ? (
                      <Pending>
                        {a.status === "paused" ? "Resuming…" : "Connecting…"}
                      </Pending>
                    ) : a.status === "paused" ? (
                      <>
                        <Play />
                        Resume reports
                      </>
                    ) : a.status === "authorizing" ? (
                      "Sign-in in progress"
                    ) : a.status === "reconnect" ? (
                      "Reconnect analytics"
                    ) : (
                      "Enable analytics"
                    )}
                  </Button>
                )}
                {a.status !== "off" && (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Action
                        disabled={!!busy}
                        variant="outline"
                        size="icon"
                        aria-label={"Manage analytics for " + a.name}
                      >
                        <Ellipsis />
                      </Action>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      {a.platform === "youtube" ? (
                        <DropdownMenuItem asChild>
                          <a
                            href="https://myaccount.google.com/connections"
                            target="_blank"
                            rel="noreferrer"
                          >
                            <ArrowUpRight />
                            Google account permissions
                          </a>
                        </DropdownMenuItem>
                      ) : (
                        <DropdownMenuItem
                          onSelect={() => setConfirm({ item: a, mode: "meta" })}
                        >
                          <Unplug />
                          How to revoke Meta access
                        </DropdownMenuItem>
                      )}
                      <DropdownMenuSeparator />
                      <DropdownMenuItem
                        variant="destructive"
                        onSelect={() => setConfirm({ item: a, mode: "delete" })}
                      >
                        <Trash2 />
                        Clear local reports
                      </DropdownMenuItem>
                      {a.platform === "youtube" &&
                        (a.enabled || a.status === "paused") && (
                          <DropdownMenuItem
                            variant="destructive"
                            onSelect={() =>
                              setConfirm({ item: a, mode: "revoke" })
                            }
                          >
                            <ShieldOff />
                            Revoke Google access
                          </DropdownMenuItem>
                        )}
                    </DropdownMenuContent>
                  </DropdownMenu>
                )}
              </div>
            </Card>
          ))}
      </section>
      {confirm?.mode === "meta" ? (
        <Modal title="Revoke Meta access" close={() => setConfirm(undefined)}>
          <p>
            Remove Reel Studio from your Meta business integrations to withdraw
            access. This can also stop publishing for {confirm.item.name} and
            other profiles on the same grant.
          </p>
          <p>
            To stop reports just for {confirm.item.name}, use Clear local
            reports instead.
          </p>
          <Button onClick={() => setConfirm(undefined)}>Close</Button>
        </Modal>
      ) : (
        confirm && (
          <Modal
            title={
              (confirm.mode === "revoke"
                ? "Revoke Google access for "
                : "Clear local reports for ") +
              confirm.item.name +
              "?"
            }
            close={() => setConfirm(undefined)}
            busy={!!busy}
          >
            <p>
              Studio will delete this account’s saved reports from this Mac and
              stop collecting new ones. Your published posts stay online. You’ll
              need to enable analytics again to resume updates.
            </p>
            {confirm.mode === "revoke" && (
              <p>
                Revoking the Google grant may also require you to reconnect
                YouTube publishing.
              </p>
            )}
            <div className="row actions">
              <Button onClick={() => setConfirm(undefined)} disabled={!!busy}>
                Cancel
              </Button>
              <Button
                variant="destructive"
                disabled={!!busy}
                onClick={() => run(confirm.item, confirm.mode)}
              >
                {busy ? (
                  <Pending>Clearing…</Pending>
                ) : confirm.mode === "revoke" ? (
                  "Revoke and clear"
                ) : (
                  "Clear local reports"
                )}
              </Button>
            </div>
          </Modal>
        )
      )}
    </>
  );
}
export function useClipAudience(value: string) {
  const query = useData<{ accounts: Account[] }>(
    "/analytics?connections_only=true",
  );
  const accounts = query.data?.accounts || [];
  const single = accounts.length === 1 ? accounts[0] : undefined;
  const selected =
    value === "auto" ? single : accounts.find((a) => a.id === value);
  const missing = value !== "auto" && value !== "" && !selected;
  const items: [string, string][] = [
    ["auto", single ? single.name : "Auto · niche only"],
    ["", "Niche only"],
    ...accounts.map((a): [string, string] => [
      a.id,
      platform[a.platform] + " · " + a.name,
    ]),
  ];
  if (missing) items.push([value, "Account unavailable"]);
  const hint = query.error
    ? "Couldn’t load accounts. Check Settings → Connectors."
    : !query.data
      ? "Checking connected accounts…"
      : missing
        ? "Choose another audience. This account is no longer connected."
        : !selected
          ? accounts.length
            ? "Select a platform account to include its watch data."
            : "Connect an account to include watch data."
          : !selected.enabled || selected.status !== "ready"
            ? "Watch data is unavailable. Check Analytics access in Connectors."
            : selected.watchAllowed === false
              ? "YouTube reports are available. Ranking needs YouTube approval."
              : "";
  return { items, hint, selected };
}

function LearningStatus({ item }: { item: Account }) {
  if (item.watchAllowed === false && item.enabled)
    return (
      <p className="hint">
        Reporting only · YouTube approval is required to learn from watch data.
      </p>
    );
  const state = item.feedback;
  if (!state) return null;
  const metric =
    item.platform === "youtube"
      ? "average percentage viewed"
      : "average watch time";
  return (
    <div className="feedback-status">
      <SlidersHorizontal size={14} />
      <span>
        Local feedback ·{" "}
        {state.active
          ? "Pattern found"
          : state.recordings >= state.minimum
            ? "No consistent pattern"
            : state.recordings + " of " + state.minimum + " recordings"}
      </span>
      <Help
        label={"automatic feedback for " + item.name}
      >{`Studio compares ${metric} around day three for new clips with 100+ views from six different recordings. Progress shows the largest group with matching settings. When an opening or layout consistently performs better, Studio can promote it ahead of higher-rated clips. Your explicit rules still apply. One in five recordings skips watch feedback for comparison. Pause reports to stop.`}</Help>
    </div>
  );
}

export function AudienceTarget({
  value,
  change,
  disabled,
}: {
  disabled?: boolean;
  value: string;
  change: (v: string) => void;
}) {
  const accounts = useData<Account[]>("/analytics/accounts");
  return (
    <Select
      label="Audience"
      disabled={disabled}
      value={value}
      onChange={change}
      items={[
        ["", "Niche only"],
        ...(accounts.data || []).map(
          (a) =>
            [a.id, platform[a.platform] + " · " + a.name] as [string, string],
        ),
      ]}
    />
  );
}
function Preferences({
  data,
  item,
  close,
  reload,
}: {
  data: Dashboard;
  item?: Account;
  close: () => void;
  reload: () => Promise<unknown>;
}) {
  const [target, setTarget] = useState(item?.id || "");
  const [genre, setGenre] = useState("Auto");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function change(code: string, active: boolean) {
    setBusy(code);
    setError("");
    try {
      await send(
        "/analytics/rules",
        { code, genre, account: target, active },
        "put",
      );
      await reload();
      notify(
        active ? "Preference saved for future clips" : "Preference removed",
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  return (
    <Modal title="Clip preferences" busy={!!busy} close={close}>
      <div className="clip-prefs">
        <p>
          Guide how Get Clips picks new moments. Changes save automatically and
          leave existing clips untouched.
        </p>
        <div className="report-grid">
          <AudienceTarget value={target} change={setTarget} disabled={!!busy} />
          <Select
            label="Content setting"
            disabled={!!busy}
            value={genre}
            items={formats}
            onChange={setGenre}
          />
        </div>
        {error && <Problem message={error} />}
        <p className="hint">
          In Clip settings, match the audience and content above. Leave{" "}
          <strong>Your reviews</strong> on under Learning. Eligible watch
          results carry more weight than review preferences.
        </p>
        {choices.map(([code, title, description]) => (
          <label key={code} className="row spread report-rule">
            <span>
              <strong>{title}</strong>
              <small>{description}</small>
            </span>
            <Switch
              aria-label={title}
              disabled={!!busy}
              checked={data.rules.some(
                (r) =>
                  r.code === code &&
                  r.genre === genre &&
                  (r.account || "") === target,
              )}
              onCheckedChange={(v) => change(code, v)}
            />
          </label>
        ))}
      </div>
    </Modal>
  );
}
const labels: Record<string, string> = {
  views: "Views",
  publicViews: "Public views",
  publicLikes: "Public likes",
  publicComments: "Public comments",
  engagedViews: "Engaged views",
  averageViewDuration: "Average watch",
  averageViewPercentage: "Average viewed",
  estimatedMinutesWatched: "Total watch time",
  subscribersGained: "Subscribers gained",
  subscribersLost: "Subscribers lost",
  ig_reels_avg_watch_time: "Average watch",
  ig_reels_video_view_total_time: "Total play time",
  reels_skip_rate: "Skip rate · est.",
  viewers: "Viewers",
  reach: "Reach · est.",
  saved: "Saves",
  shares: "Shares",
  likes: "Likes",
  comments: "Comments",
};
const metricHelp: Record<string, string> = {
  views: "Views reported by the platform. Replays can count more than once.",
  publicViews:
    "The public counter at the last check. YouTube’s detailed report can arrive later.",
  publicLikes: "Likes shown on YouTube at the last check.",
  publicComments: "Comments shown on YouTube at the last check.",
  engagedViews:
    "Times viewers stayed past the opening seconds of a Short. Loops are excluded.",
  averageViewDuration: "Average time watched per view in the reported period.",
  averageViewPercentage:
    "Average portion watched. Replays can push this above 100%.",
  estimatedMinutesWatched:
    "Estimated time people spent watching this video during the report period.",
  subscribersGained: "Subscriptions YouTube attributes to this video.",
  subscribersLost: "Unsubscriptions YouTube attributes to this video.",
  ig_reels_avg_watch_time:
    "The average time Instagram reports people spent watching this Reel.",
  ig_reels_video_view_total_time:
    "Time spent playing the Reel, including replays.",
  reels_skip_rate:
    "Instagram’s estimate of how often viewers skipped the Reel in the first three seconds.",
  viewers: "Viewers reported by Instagram for this Reel.",
  reach: "Estimated number of distinct accounts that saw the Reel.",
  saved: "Times people saved this Reel to revisit it.",
  shares: "Times viewers shared the clip.",
  likes: "Likes the platform reported for this clip.",
  comments: "Comments the platform reported for this clip.",
};
function displayMetric(key: string, value: number) {
  const human = (n: number) =>
    n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (key === "averageViewPercentage" || key === "reels_skip_rate")
    return human(value) + "%";
  if (key === "estimatedMinutesWatched") return human(value) + " min";
  if (key === "averageViewDuration") return human(value) + " s";
  if (key.startsWith("ig_reels_"))
    return value >= 60000
      ? human(value / 60000) + " min"
      : human(value / 1000) + " s";
  return human(value);
}

function Numbers({
  metrics,
  short = false,
}: {
  metrics: Metrics;
  short?: boolean;
}) {
  return (
    <div className="report-metrics">
      {Object.keys(labels)
        .filter((k) => typeof metrics[k] === "number")
        .slice(0, short ? 4 : undefined)
        .map((k) => (
          <div key={k}>
            <div className="metric-label">
              {labels[k]}
              <Help label={labels[k]}>{metricHelp[k]}</Help>
            </div>
            <strong>{displayMetric(k, metrics[k] as number)}</strong>
          </div>
        ))}
    </div>
  );
}
function PostDetails({
  post,
  item,
  close,
  review,
}: {
  post: string;
  item: Account;
  close: () => void;
  review: () => void;
}) {
  const report = useData<Report>(
    "/analytics/posts/" +
      encodeURIComponent(post) +
      "?generation=" +
      item.generation +
      "&account=" +
      item.id,
    15000,
  );
  const d = report.data;
  const video = useRef<HTMLVideoElement>(null);
  const [snapshot, pick] = useState("");
  const r = snapshot
    ? d?.reports.find((entry) => entry.observed === snapshot)
    : d?.reports[0];
  const daily = (r?.metrics.daily || []) as (string | number)[][];
  const curve = (r?.metrics.retention || []) as number[][];
  function seek(position: number) {
    const v = video.current;
    if (v && Number.isFinite(v.duration)) v.currentTime = position * v.duration;
  }
  const history = (d?.reports || [])
    .filter((entry) => !snapshot || entry.observed <= snapshot)
    .flatMap((entry) =>
      typeof entry.metrics.views === "number"
        ? [{ label: when(entry.observed), value: entry.metrics.views }]
        : [],
    )
    .reverse();
  return (
    <Modal title="Published clip" close={close}>
      {report.error ? (
        <Problem message={report.error.message} />
      ) : !d ? (
        <Loading />
      ) : d.account !== item.id ? (
        <Problem message="This publication belongs to a different account." />
      ) : (
        <div className="report-details">
          <AccountLabel item={item} />
          <h2>{d.title}</h2>
          {d.video && (
            <video
              ref={video}
              controls
              playsInline
              preload="metadata"
              src={media(d.video)}
            />
          )}
          <p>{d.caption}</p>
          <small>
            {states[d.status]} · {when(d.published)} ·{" "}
            {d.coverConfirmed ? "Cover confirmed" : "No confirmed custom cover"}
          </small>
          {(d.reports.length > 1 || snapshot) && (
            <Select
              label="Report observed"
              value={snapshot}
              onChange={pick}
              items={[
                ["", "Latest report"],
                ...d.reports.map(
                  (v) => [v.observed, when(v.observed)] as [string, string],
                ),
              ]}
            />
          )}
          {r ? (
            <>
              <strong>
                {platform[item.platform]} ·{" "}
                {period(item, r.metrics, r.observed)}
              </strong>
              {item.platform === "instagram" && history.length > 1 && (
                <section>
                  <h3>Lifetime views at each check</h3>
                  <Chart
                    title="Instagram lifetime views"
                    points={history}
                    accent={accent.instagram}
                  />
                  <Disclosure title="View counts by check">
                    {history.map((p, i) => (
                      <div className="row spread" key={i}>
                        <span>{p.label}</span>
                        <strong>{p.value.toLocaleString()}</strong>
                      </div>
                    ))}
                  </Disclosure>
                </section>
              )}
              {daily.length > 0 && (
                <section>
                  <h3>Daily views · Pacific time</h3>
                  <Chart
                    title="YouTube daily views"
                    points={daily.map(([date, count]) => ({
                      label: String(date).slice(5),
                      description: String(date),
                      value: Number(count),
                    }))}
                    accent={accent.youtube}
                  />
                  <Disclosure title="Daily view counts">
                    <div className="report-days">
                      {daily.map(([date, count]) => (
                        <div key={date} className="row spread">
                          <time>{date}</time>
                          <strong>{Number(count).toLocaleString()}</strong>
                        </div>
                      ))}
                    </div>
                  </Disclosure>
                </section>
              )}
              <Numbers metrics={r.metrics} />
              <small>
                Only reported measurements appear here. Missing values aren’t
                counted as zero.
              </small>
              {item.platform === "youtube" && !curve.length && (
                <p className="hint">
                  YouTube hasn’t returned retention for these dates.
                </p>
              )}
              {curve.length > 0 && (
                <div>
                  <strong>Audience retention</strong>
                  <p className="hint">
                    {d.video && "Select a point to jump to that moment. "}
                    Replays can take retention above 100%. The horizontal axis
                    shows the percentage of the clip elapsed.
                  </p>
                  <Chart
                    title="Audience retention"
                    retention
                    accent="#ad94ff"
                    select={d.video ? (i) => seek(curve[i][0]) : undefined}
                    points={curve.map(([x, y]) => ({
                      label: Math.round(100 * x) + "% elapsed",
                      position: x,
                      value: Math.round(y * 1000) / 10,
                    }))}
                  />
                  <Disclosure title="Retention by position">
                    {curve.map(([x, y]) => (
                      <div className="row spread" key={x}>
                        {d.video ? (
                          <Button onClick={() => seek(x)}>
                            Jump to {Math.round(100 * x)}%
                          </Button>
                        ) : (
                          <span>{Math.round(100 * x)}% elapsed</span>
                        )}
                        <strong>{Math.round(100 * y)}% retention</strong>
                      </div>
                    ))}
                  </Disclosure>
                </div>
              )}
            </>
          ) : (
            <p className="hint">
              {snapshot
                ? "This snapshot has expired or was updated. Select Latest report."
                : item.enabled
                  ? "No measurements available yet. A missing result is different from zero."
                  : "Enable reporting in Connectors."}
            </p>
          )}
          <Disclosure title="Studio edit details">
            <p>
              {[
                d.editorial.trial,
                d.editorial.genre,
                d.editorial.layout,
                d.editorial.theme,
                d.editorial.headline,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <Link className="textlink" to={"/projects/" + d.project}>
              Open project
            </Link>
          </Disclosure>
          <Button onClick={review}>
            <SlidersHorizontal size={16} />
            Clip preferences
          </Button>
        </div>
      )}
    </Modal>
  );
}
function JobReport({ job }: { job: string }) {
  const query = useData<{ account: string; post: string }>(
    "/analytics/publications/" + encodeURIComponent(job),
  );
  if (query.error)
    return (
      <>
        <Problem message={query.error.message} />
        <Link className="textlink" to="/analytics">
          Back to Analytics
        </Link>
      </>
    );
  if (!query.data) return <Loading message="Finding the published clip…" />;
  return (
    <Navigate replace to={"/analytics?" + new URLSearchParams(query.data)} />
  );
}
export function Analytics() {
  const [params] = useSearchParams();
  const job = params.get("job");
  return job ? (
    <JobReport job={job} />
  ) : (
    <DashboardView key={params.get("account")} />
  );
}
function GettingStarted({ item }: { item?: Account }) {
  const connected = !!item?.enabled;
  const projects = useProjects();
  const startNew = projects.data?.every((p) => p.archived || p.deleted_at);
  return (
    <Card className="report-empty">
      <span className="report-mark">
        <ChartNoAxesCombined size={25} />
      </span>
      <h2>
        {!item
          ? "Connect your first account"
          : connected
            ? "Waiting for your first published clip"
            : item.status === "paused"
              ? "Reports are paused"
              : "Enable reports for this account"}
      </h2>
      <p>
        {connected
          ? startNew
            ? "Create clips from a link or recording. Choose Upload on a finished clip and select this account to start tracking it."
            : "Open a project, choose Upload on a clip, then select this account. Studio checks performance once the post is live."
          : item
            ? reportHint(item)
            : "Choose a YouTube channel or an Instagram professional profile for this niche."}
      </p>
      <ol className="report-steps">
        {["Connect account", "Enable analytics", "Publish a clip"].map(
          (step, i) => {
            const done = i === 0 ? !!item : i === 1 && connected;
            const Icon = done ? CheckCircle2 : Circle;
            return (
              <li key={step} className={done ? "complete" : ""}>
                <Icon size={16} />
                <span className="sr-only">
                  {done ? "Complete. " : "Pending. "}
                </span>
                {step}
              </li>
            );
          },
        )}
      </ol>
      <Action asChild>
        <Link
          to={
            connected
              ? startNew
                ? "/"
                : "/projects"
              : item
                ? "/settings/connectors#reports"
                : "/settings/connectors"
          }
        >
          {connected
            ? startNew
              ? "Create clips"
              : "Choose a clip"
            : item
              ? "Manage analytics"
              : "Open Connectors"}
          <ArrowRight />
        </Link>
      </Action>
      <small>
        Only posts published through Studio appear here. Earlier account history
        stays on the platform.
      </small>
    </Card>
  );
}
function period(item: Account, metrics: Metrics, observed?: string) {
  if (item.platform === "instagram") return "Lifetime at " + when(observed);
  if (metrics.through)
    return String(metrics.start) + " – " + String(metrics.through) + " Pacific";
  return "Public counts at " + when(observed) + " · Analytics pending";
}

function viewLabel(p: Post, item: Account) {
  if (!item.enabled) return "Reports off";
  if (typeof p.metrics?.views === "number")
    return p.metrics.views.toLocaleString() + " views";
  if (typeof p.metrics?.publicViews === "number")
    return p.metrics.publicViews.toLocaleString() + " public views";
  if (p.status === "private") return "Make public to track";
  if (p.status === "unavailable") return "No report";
  return p.metrics ? "View report" : "Awaiting report";
}

function ClipChart({
  posts,
  item,
  open,
}: {
  posts: Post[];
  item: Account;
  open: (post: Post) => void;
}) {
  const [selection, choose] = useState("views");
  const keys = [
    "views",
    "reach",
    "saved",
    "likes",
    "shares",
    "comments",
    "engagedViews",
    "subscribersGained",
  ].filter(
    (key) =>
      posts.filter((p) => typeof p.metrics?.[key] === "number").length >= 2,
  );
  if (!keys.length) return null;
  const metric = keys.includes(selection) ? selection : keys[0];
  const title =
    platform[item.platform] + " · " + labels[metric].toLowerCase() + " by clip";
  const measured = posts
    .filter((p) => typeof p.metrics?.[metric] === "number")
    .slice(0, 8)
    .reverse();
  return (
    <Card className="report-panel recent-views">
      <div className="row spread">
        <div className="row">
          <strong>{title}</strong>
          <Help label={title}>
            {metricHelp[metric] +
              " Older clips have had more time to collect results. Only reported values are shown."}
          </Help>
        </div>
        {keys.length > 1 && (
          <Select
            label={platform[item.platform] + " metric"}
            value={metric}
            onChange={choose}
            items={keys.map((k) => [k, labels[k]])}
          />
        )}
      </div>
      <small>Oldest to newest · Select a bar to open its report.</small>
      <Chart
        title={title}
        metric={labels[metric]}
        points={measured.map((p, i) => ({
          label: "#" + (i + 1),
          value: p.metrics![metric] as number,
          description: p.title + " · " + period(item, p.metrics!, p.observed),
        }))}
        accent={accent[item.platform]}
        select={(index) => open(measured[index])}
      />
      <Disclosure title={labels[metric] + " by clip"}>
        {measured.map((p, i) => (
          <Button key={p.id} className="report-row" onClick={() => open(p)}>
            <span>
              #{i + 1} · {p.title}
            </span>
            <span>{displayMetric(metric, p.metrics![metric] as number)}</span>
          </Button>
        ))}
      </Disclosure>
    </Card>
  );
}

function PlatformSummary({
  item,
  posts,
  open,
}: {
  item: Account;
  posts: Post[];
  open: (p: Post) => void;
}) {
  const latest = posts.find((p) => p.metrics) || posts[0];
  if (!latest)
    return (
      <Card className="report-panel compact-account flex-row">
        <AccountLabel item={item} />
        <ReportStatus item={item} />
        <LearningStatus item={item} />
        <Link className="textlink" to={"/analytics?account=" + item.id}>
          {platform[item.platform]} reports <ChevronRight size={16} />
        </Link>
      </Card>
    );
  return (
    <Card className={"report-panel platform-summary " + item.platform}>
      <div className="row spread">
        <AccountLabel item={item} />
        <ReportStatus item={item} />
      </div>
      <LearningStatus item={item} />
      {!item.enabled ? (
        <CardDescription>{reportHint(item)}</CardDescription>
      ) : (
        <>
          <div>
            <small>
              {latest.metrics
                ? "Most recent clip with a report"
                : "Latest upload"}
            </small>
            <button className="summary-title" onClick={() => open(latest)}>
              {latest.title || "Published clip"} <ArrowUpRight size={16} />
            </button>
            <small>
              {latest.metrics
                ? period(item, latest.metrics, latest.observed)
                : viewLabel(latest, item)}
            </small>
          </div>
          {latest.metrics && <Numbers metrics={latest.metrics} short />}
        </>
      )}
      <Action asChild variant="secondary" className="mt-auto">
        <Link to={"/analytics?account=" + item.id}>
          {platform[item.platform]} reports <ArrowRight />
        </Link>
      </Action>
    </Card>
  );
}

function Compare({ data, open }: { data: Dashboard; open: (p: Post) => void }) {
  const youtube = data.accounts.find((a) => a.platform === "youtube");
  const instagram = data.accounts.find((a) => a.platform === "instagram");
  const missing = youtube ? "Instagram" : "YouTube";
  return (
    <Card className="report-panel comparisons">
      <CardTitle>
        Same clip on both platforms{" "}
        <Help label="same-clip comparison">
          {
            "Studio matches the exact edit and exported video within this niche, even if titles differ. For repeat uploads, only the latest successful upload on each platform appears."
          }
        </Help>
      </CardTitle>
      {!youtube || !instagram ? (
        <div className="row spread">
          <CardDescription>
            Connect {missing} in this niche to compare a clip across YouTube and
            Instagram.
          </CardDescription>
          <Action asChild variant="outline">
            <Link to="/settings/connectors">
              Connect {missing} <ArrowRight />
            </Link>
          </Action>
        </div>
      ) : !data.pairs.length ? (
        <CardDescription>
          No matching uploads here yet. In Upload, select both accounts for the
          same finished clip.
        </CardDescription>
      ) : (
        <>
          <CardDescription>
            Reporting periods and view definitions differ. Each column shows the
            platform’s own numbers.
          </CardDescription>
          {data.pairs.map(({ youtube: y, instagram: i }) => (
            <Disclosure
              key={y.id + i.id}
              title={
                <span className="match-title">
                  <strong>{y.title || i.title || "Published clip"}</strong>
                  <small>
                    YouTube · {viewLabel(y, youtube)}　 Instagram ·{" "}
                    {viewLabel(i, instagram)}
                  </small>
                </span>
              }
            >
              <div className="platform-columns">
                {[youtube, instagram].map((item) => {
                  const p = item.platform === "youtube" ? y : i;
                  return (
                    <section className="match-side" key={item.id}>
                      <AccountLabel item={item} />
                      <div>
                        <strong>{p.title || "Published clip"}</strong>
                        <small>
                          {p.published
                            ? "Published " + when(p.published)
                            : states[p.status]}
                        </small>
                        <small>
                          {p.metrics
                            ? period(item, p.metrics, p.observed)
                            : viewLabel(p, item)}
                        </small>
                      </div>
                      {p.metrics && <Numbers metrics={p.metrics} />}
                      <Button onClick={() => open(p)}>
                        Open {platform[item.platform]} report{" "}
                        <ChevronRight size={16} />
                      </Button>
                    </section>
                  );
                })}
              </div>
            </Disclosure>
          ))}
        </>
      )}
    </Card>
  );
}

function DashboardView() {
  const [params, route] = useSearchParams();
  const account = params.get("account") || "";
  const [page, setPage] = useState(0);
  const [preferences, setPreferences] = useState(false);
  const [genre, setGenre] = useState("");
  const [days, setDays] = useState("0");
  const [series, setSeries] = useState("");
  const [post, show] = useState<{ id: string; account: string }>();
  const [busy, setBusy] = useState(false);
  const status = useStatus().data;
  const niche = status?.niche;
  const filters = account
    ? new URLSearchParams({
        account,
        genre,
        days,
        series,
        offset: String(page * 25),
      })
    : new URLSearchParams({ overview: "true", offset: String(page * 10) });
  const q = useData<Dashboard>("/analytics?" + filters, 15000);
  const d = q.data;
  const item = d?.accounts.find((a) => a.id === account);
  const selected = d?.accounts.find((a) => a.id === (post?.account || account));
  const current = post?.id || params.get("post");
  const open = (p: Post) => show({ id: p.id, account: p.account });
  const close = () => {
    show(undefined);
    if (params.has("post"))
      route(item ? { account: item.id } : {}, { replace: true });
  };
  async function refresh() {
    if (!item) return;
    setBusy(true);
    try {
      const response = await send<{ queued: boolean }>(
        "/analytics/accounts/" + item.id + "/refresh",
      );
      notify(
        response.queued
          ? "Refresh queued"
          : "Recently refreshed. Check again in two minutes.",
      );
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (q.error)
    return (
      <>
        <Problem message={q.error.message} retry={() => void q.refetch()} />
        {account && (
          <Link className="textlink" to="/analytics">
            Back to Analytics
          </Link>
        )}
      </>
    );

  const paging = d && (page > 0 || d.more) && (
    <div className="row spread">
      <Button disabled={!page} onClick={() => setPage(page - 1)}>
        Previous
      </Button>
      <span>Page {page + 1}</span>
      <Button disabled={!d.more} onClick={() => setPage(page + 1)}>
        Next
      </Button>
    </div>
  );
  return (
    <div className="reports">
      <div className="row spread">
        <div>
          <h1>Analytics</h1>
          <p className="reports-lead">
            Clips published through Studio in <strong>{niche?.name}</strong>
          </p>
        </div>
        <Button disabled={!d} onClick={() => setPreferences(true)}>
          <SlidersHorizontal size={16} />
          Clip preferences
        </Button>
      </div>
      {!d ? (
        <Loading message="Loading analytics…" />
      ) : (
        <Tabs
          value={account || "overview"}
          onValueChange={(id) =>
            route(id === "overview" ? {} : { account: id })
          }
        >
          <TabsList aria-label="Analytics sections">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            {d.accounts.map((a) => (
              <TabsTrigger key={a.id} value={a.id}>
                {platform[a.platform]}
              </TabsTrigger>
            ))}
          </TabsList>
          <TabsContent value="overview">
            {!d.accounts.length ? (
              <GettingStarted />
            ) : (
              <>
                <div className="platform-columns">
                  {d.accounts.map((a) => (
                    <PlatformSummary
                      key={a.id}
                      item={a}
                      posts={d.posts.filter((p) => p.account === a.id)}
                      open={open}
                    />
                  ))}
                </div>
                {!d.posts.length && (
                  <GettingStarted
                    item={d.accounts.find((a) => a.enabled) || d.accounts[0]}
                  />
                )}
                <div className="platform-columns">
                  {d.accounts.map((a) => (
                    <ClipChart
                      key={a.id}
                      item={a}
                      posts={d.posts.filter((p) => p.account === a.id)}
                      open={open}
                    />
                  ))}
                </div>
                <Compare data={d} open={open} />
                {paging}
              </>
            )}
          </TabsContent>
          {item && (
            <TabsContent value={item.id}>
              <div className="row spread platform-identity">
                <AccountLabel item={item} />
                <ReportStatus item={item} />
              </div>
              <LearningStatus item={item} />
              <div className="report-tools">
                <div className="row">
                  <Clock3 size={16} />
                  <span>
                    {!item.enabled
                      ? reportHint(item)
                      : !status?.worker && status
                        ? "Start the local worker to update reports."
                        : item.syncing
                          ? "Checking for new reports…"
                          : item.status === "retry"
                            ? reportHint(item)
                            : item.checked
                              ? "Last check " + when(item.checked)
                              : "Updates run automatically"}
                  </span>
                  {item.enabled && (
                    <Help label="report updates">
                      Studio checks after publishing and again around 1, 2, 3, 7
                      and 28 days. Refresh queues a check for this account. Wait
                      two minutes between requests.
                    </Help>
                  )}
                </div>
                <div className="access-actions">
                  {item.enabled && (
                    <Button
                      disabled={
                        busy || item.syncing || status?.worker === false
                      }
                      onClick={refresh}
                    >
                      <RefreshCw
                        size={15}
                        className={busy || item.syncing ? "spin" : ""}
                      />
                      {busy || item.syncing ? "Refreshing…" : "Refresh"}
                    </Button>
                  )}
                  <Action variant={item.enabled ? "ghost" : "outline"} asChild>
                    <Link to="/settings/connectors#reports">
                      <Settings2 />
                      {item.enabled ? "Manage access" : "Open Connectors"}
                    </Link>
                  </Action>
                </div>
              </div>
              <form
                className="report-grid report-filters"
                onSubmit={(e) => {
                  e.preventDefault();
                  setPage(0);
                  setSeries(
                    String(
                      new FormData(e.currentTarget).get("series") || "",
                    ).trim(),
                  );
                }}
              >
                <Select
                  label="Content format"
                  items={[["", "All formats"], ...formats.slice(1)]}
                  value={genre}
                  onChange={(v) => {
                    setGenre(v);
                    setPage(0);
                  }}
                />
                <Select
                  label="Published"
                  value={days}
                  items={[
                    ["0", "Any time"],
                    ["7", "Last 7 days"],
                    ["30", "Last 30 days"],
                    ["90", "Last 90 days"],
                  ]}
                  onChange={(v) => {
                    setDays(v);
                    setPage(0);
                  }}
                />
                <label>
                  Project or series
                  <Input
                    name="series"
                    maxLength={90}
                    key={series}
                    defaultValue={series}
                    placeholder="Project name"
                  />
                </label>
                <Button type="submit">Search projects</Button>
              </form>

              {page > 0 && !d.posts.length ? (
                <Card className="report-panel">
                  No more clips on this page. Return to the previous page.
                </Card>
              ) : !d.posts.length && (genre || days !== "0" || series) ? (
                <Card className="report-empty">
                  <h2>No matching clips</h2>
                  <Button
                    onClick={() => {
                      setGenre("");
                      setDays("0");
                      setSeries("");
                      setPage(0);
                    }}
                  >
                    Clear filters
                  </Button>
                </Card>
              ) : !d.posts.length ? (
                <GettingStarted item={item} />
              ) : (
                <>
                  <ClipChart item={item} posts={d.posts} open={open} />
                  <Card className="report-panel">
                    <CardTitle>
                      <BarChart3 size={18} />
                      Published clips
                    </CardTitle>
                    <CardDescription>
                      Open a clip to see its {platform[item.platform]} report
                      and editing choices.
                    </CardDescription>
                    {d.posts.map((p) => (
                      <Button
                        key={p.id}
                        className="report-row"
                        onClick={() => open(p)}
                      >
                        <span>
                          {p.title || "Published clip"}
                          <small>
                            {states[p.status]} ·{" "}
                            {when(p.published || p.created)}
                          </small>
                        </span>
                        <span>
                          {viewLabel(p, item)} <ChevronRight size={15} />
                        </span>
                      </Button>
                    ))}
                  </Card>
                </>
              )}
              {paging}
            </TabsContent>
          )}
        </Tabs>
      )}
      <p className="row hint">
        <LockKeyhole size={14} /> Reports stay in this niche. Get Clips uses one
        account at a time. Manage reviews and watch data in Clip settings →
        Learning.
      </p>
      {current && selected && !preferences && (
        <PostDetails
          key={current + selected.generation}
          post={current}
          item={selected}
          close={close}
          review={() => setPreferences(true)}
        />
      )}
      {preferences && d && (
        <Preferences
          data={d}
          item={selected}
          close={() => setPreferences(false)}
          reload={q.refetch}
        />
      )}
    </div>
  );
}
