import { broadcastReports } from "./analytics";
import { JobStatus, JobTime, WorkerStatus } from "./job-status";
import { useState } from "react";
import { Link } from "react-router";
import {
  CalendarClock,
  CalendarDays,
  Send,
  SquarePlay,
  Camera,
  ArrowUpRight,
  Unplug,
  Ellipsis,
  RefreshCw as ReconnectIcon,
  ChevronRight,
  CalendarPlus,
  Pencil,
} from "lucide-react";
import { useData, send, notify, useStatus } from "@studio/core";
import {
  Button,
  Pending,
  Modal,
  Problem,
  Loading,
  Empty,
  Disclosure,
  Tip,
} from "@studio/ui";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@studio/ui/shadcn/dropdown-menu";
import { Select } from "@studio/ui/select";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Badge } from "@studio/ui/shadcn/badge";
import { Card, CardTitle, CardDescription } from "@studio/ui/shadcn/card";
import { Input } from "@studio/ui/shadcn/input";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";

export const platforms = ["youtube", "instagram"] as const;
export type Platform = (typeof platforms)[number];
const labels = { youtube: "YouTube", instagram: "Instagram" };
export const flows = [
  {
    id: "now",
    label: "Publish now",
    icon: Send,
    description: "Upload after the clip passes its checks.",
  },
  {
    id: "schedule",
    label: "Schedule",
    icon: CalendarClock,
    description: "Pick a date and time for this post.",
  },
  {
    id: "slot",
    label: "Next available slot",
    icon: CalendarDays,
    description: "Use each account’s next free posting time.",
  },
] as const;
type Slots = { days: number[]; time: string; zone: string };
export type Account = { id: string; name: string; slots: Slots | null };
export type Destination = Account & { platform: Platform; key: string };
export function destinationsFor(data: Accounts) {
  return platforms.flatMap((platform) =>
    data[platform].accounts.map((account) => ({
      ...account,
      platform,
      key: platform + ":" + account.id,
    })),
  );
}
type Connector = {
  configured: boolean;
  needsSecret?: boolean;
  waiting?: string | null;
  connecting?: boolean;
  cancelled?: boolean;
  choices?: { key: string; label: string }[];
  issue?: string;
  accounts: Account[];
};
export type Accounts = Record<Platform, Connector>;
export const useAccounts = (interval?: number) =>
  useData<Accounts>("/automations/connectors", interval);
type Entry = {
  id: string;
  project: string;
  state: string;
  stage: string;
  platform: Platform;
  account: string;
  accountId: string;
  hasReceipt?: boolean;
  title: string;
  at: string;
  mode: string;
  error?: string;
  result?: { remote: string; url?: string; warning?: string };
};
export const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function Connection({
  platform,
  connection,
}: {
  platform: Platform;
  connection: Connector;
}) {
  const [busy, setBusy] = useState(false),
    [error, fail] = useState(""),
    [unlink, ask] = useState<Account | null>(null);
  const [reconnect, askReconnect] = useState(false);
  const [schedule, editSchedule] = useState<Account | null>(null);
  const { accounts, configured } = connection;
  const Icon = platform === "youtube" ? SquarePlay : Camera;
  const [authorizing, setAuthorizing] = useState(false);
  const { refetch: refreshAccounts } = useAccounts(
    authorizing || connection.connecting ? 1200 : undefined,
  );
  async function cancelLogin() {
    if (!connection.waiting) return;
    try {
      const { cancelled } = await send<{ cancelled: boolean }>(
        "/automations/instagram/cancel-login?attempt=" +
          encodeURIComponent(connection.waiting),
      );
      if (!cancelled)
        notify("That sign-in has ended. Checking account status…");
    } catch (e) {
      notify((e as Error).message);
    }
  }
  const choices = connection.choices ?? [];
  const instagram = platform === "instagram";
  const message = !busy && (error || connection.issue);
  const pending =
    authorizing || !!connection.waiting || !!connection.connecting;
  async function update(action: "connect" | "disconnect", id?: string) {
    setBusy(true);
    setAuthorizing(action === "connect" && !id);
    fail("");
    try {
      const result = await send<{
        url?: string;
        cancelled?: boolean;
        choices?: Connector["choices"];
        name?: string;
      }>(
        "/automations/connectors/" + platform + "/" + action,
        action === "connect"
          ? id
            ? { choice: id }
            : undefined
          : { account: id },
      );
      if (action === "disconnect") broadcastReports();
      if (result.url && instagram) {
        const target = new URL(result.url);
        if (
          target.origin !== "https://www.facebook.com" ||
          target.pathname !== "/dialog/oauth"
        )
          throw new Error("Unexpected sign-in address. Please try again.");
        window.location.assign(target.href);
        return;
      }
      if (result.cancelled) return notify("Instagram sign-in cancelled");
      if (result.choices?.length) return;
      ask(null);
      notify(
        action === "connect"
          ? result.name + " connected"
          : "Account disconnected",
      );
    } catch (e) {
      fail((e as Error).message);
      void refreshAccounts();
    } finally {
      setBusy(false);
      setAuthorizing(false);
    }
  }
  return (
    <Card className={"panel connector " + platform}>
      <div className="row spread">
        <CardTitle className="row">
          <span className="platform-symbol">
            <Icon />
          </span>
          {labels[platform]}
        </CardTitle>
        <Badge variant="outline" className={accounts.length ? "ready" : ""}>
          {pending
            ? "Connecting…"
            : choices.length
              ? "Choose account"
              : accounts.length
                ? "Connected"
                : message
                  ? "Needs attention"
                  : configured
                    ? "Ready to connect"
                    : "Setup needed"}
        </Badge>
      </div>
      <CardDescription>
        {instagram
          ? "Share public Reels from Creator and Business profiles."
          : "Publish Shorts and videos to your YouTube channels."}
      </CardDescription>
      {accounts.length > 0 && (
        <div className="profile-list">
          {accounts.map((item) => (
            <div className="profile-entry" key={item.id}>
              <div>
                <strong>{item.name}</strong>
                <p className="hint">
                  {accounts.some(
                    (other) => other.id !== item.id && other.name === item.name,
                  ) && <span>{item.id} · </span>}
                  {item.slots
                    ? item.slots.time + " · " + item.slots.zone
                    : "No weekly schedule"}
                </p>
              </div>
              <Tip label="Choose when this account posts with Next available slot.">
                <Action
                  variant="outline"
                  size="sm"
                  disabled={busy || pending}
                  onClick={() => editSchedule(item)}
                >
                  <CalendarClock />
                  Schedule
                </Action>
              </Tip>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Action
                    variant="ghost"
                    size="icon"
                    disabled={busy || pending}
                    aria-label={"Manage " + item.name}
                  >
                    <Ellipsis />
                  </Action>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onSelect={() => editSchedule(item)}>
                    <CalendarClock />
                    Posting schedule
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <a
                      href={
                        instagram
                          ? "https://www.instagram.com/" +
                            encodeURIComponent(item.name.slice(1)) +
                            "/"
                          : "https://www.youtube.com/channel/" +
                            encodeURIComponent(item.id)
                      }
                      target="_blank"
                      rel="noreferrer"
                    >
                      <ArrowUpRight />
                      View {instagram ? "profile" : "channel"}
                    </a>
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    variant="destructive"
                    onSelect={() => {
                      fail("");
                      ask(item);
                    }}
                  >
                    <Unplug />
                    Disconnect
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          ))}
        </div>
      )}
      {reconnect && (
        <Modal
          title={"Reconnect " + labels[platform] + "?"}
          close={() => askReconnect(false)}
        >
          <p>
            Use this if Studio can no longer publish. Sign in with the same{" "}
            {instagram ? "Instagram profile" : "YouTube channel"} for this
            niche.
          </p>
          <p>
            Reconnecting clears this account’s local reports. You’ll need to
            enable analytics again. Your posts stay online.
          </p>
          {instagram && (
            <p>
              Choose Instagram and the matching business portfolio. Meta
              requires messaging access. Studio never reads or sends messages.
            </p>
          )}
          <div className="row actions">
            <Button onClick={() => askReconnect(false)}>Cancel</Button>
            <Button
              $primary
              onClick={() => {
                askReconnect(false);
                void update("connect");
              }}
            >
              Continue to sign-in
            </Button>
          </div>
        </Modal>
      )}
      {unlink && (
        <Modal
          title={"Disconnect " + unlink.name + "?"}
          busy={busy}
          close={() => ask(null)}
        >
          <p>
            Studio will remove this account, its posting schedule, reports and
            account preferences. Links to these reports will stop working
            permanently. Published posts stay online. Finish or cancel pending
            uploads first.
          </p>
          {error && <Problem message={error} />}
          <div className="row spread">
            <Button disabled={busy} onClick={() => ask(null)}>
              Keep connected
            </Button>
            <Action
              variant="destructive"
              disabled={busy}
              onClick={() => update("disconnect", unlink.id)}
            >
              Disconnect account
            </Action>
          </div>
        </Modal>
      )}
      {schedule && (
        <Schedule
          platform={platform}
          account={schedule}
          close={() => editSchedule(null)}
        />
      )}
      {message && !unlink && <Problem message={message} />}
      {connection.cancelled && !pending && !message && (
        <p className="hint" role="status">
          Sign-in cancelled. Your accounts are unchanged.
        </p>
      )}
      {pending ? (
        <div className="instagram-choices">
          <Pending>
            {instagram
              ? connection.waiting
                ? "Finish the current Instagram sign-in with Meta…"
                : "Checking connection…"
              : "Choose a channel in Google…"}
          </Pending>
          {connection.waiting && (
            <Button onClick={cancelLogin}>Cancel sign-in</Button>
          )}
        </div>
      ) : choices.length ? (
        <div className="instagram-choices">
          <p>Choose the Instagram profile to connect.</p>
          {choices.map((item) => (
            <Action
              key={item.key}
              disabled={busy}
              variant="outline"
              onClick={() => update("connect", item.key)}
            >
              <Camera />
              {item.label}
            </Action>
          ))}
          <p className="hint">
            Only the profile you choose is saved. This list expires in five
            minutes.
          </p>
          <Action
            variant="ghost"
            disabled={busy}
            onClick={() =>
              accounts.length ? askReconnect(true) : update("connect")
            }
          >
            Sign in again
          </Action>
        </div>
      ) : connection.needsSecret ? (
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            const input = event.currentTarget.elements.namedItem(
              "secret",
            ) as HTMLInputElement;
            setBusy(true);
            fail("");
            try {
              await send(
                "/automations/meta-secret",
                { secret: input.value },
                "put",
              );
              input.value = "";
              notify("Meta app saved. Connect Instagram to select an account.");
            } catch (e) {
              fail((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <label>
            Meta app secret
            <Input
              name="secret"
              type="password"
              autoComplete="off"
              required
              maxLength={32}
            />
          </label>
          <p className="hint">
            From Meta → App settings → Basic. Saved in your local .env file.
          </p>
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save app secret"}
          </Button>
        </form>
      ) : configured ? (
        <div className="instagram-choices">
          {accounts.length > 0 ? (
            <p className="hint">
              Only reconnect if publishing stops working. Use Analytics access
              below for reports.
            </p>
          ) : (
            instagram && (
              <p className="hint">
                Choose Instagram, then select your business portfolio. Meta
                requires messaging permission. Studio never reads or sends
                messages.
              </p>
            )
          )}
          <Action
            variant={accounts.length ? "outline" : "default"}
            disabled={busy}
            onClick={() =>
              accounts.length ? askReconnect(true) : update("connect")
            }
          >
            {accounts.length ? (
              <>
                <ReconnectIcon /> Reconnect{" "}
                {instagram ? "Instagram" : "YouTube"}
              </>
            ) : instagram ? (
              "Continue with Instagram"
            ) : (
              "Connect YouTube"
            )}
          </Action>
        </div>
      ) : (
        <Disclosure title={<>Set up {labels[platform]}</>}>
          <p>
            {platform === "youtube"
              ? "Use a Google Desktop OAuth client with YouTube Data API v3. Add YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET to .env. The search key alone cannot upload."
              : "Set up Instagram Unified Login and add META_APP_ID and META_UNIFIED_CONFIG_ID to .env."}
          </p>
          <a
            className="textlink"
            href={
              platform === "youtube"
                ? "https://console.cloud.google.com/auth/clients"
                : "https://developers.facebook.com/apps/"
            }
            rel="noreferrer"
            target="_blank"
          >
            Open developer console ↗
          </a>
          <p>Refresh after saving. Access grants stay in macOS Keychain.</p>
        </Disclosure>
      )}
    </Card>
  );
}

export function PublishingAccounts() {
  const { data, error, refetch } = useAccounts(5000);
  const niche = useStatus().data?.niche;
  if (error)
    return (
      <Problem message="Publishing connections unavailable." retry={refetch} />
    );
  if (!data) return <Loading />;
  return (
    <>
      <div className="connection-intro">
        <h2 className="group-heading">Publishing accounts</h2>
        <p>
          Connect one account per platform for <strong>{niche?.name}</strong>.
          Choose a clip and approve it before Studio publishes anything.
        </p>
      </div>
      <div className="account-grid">
        {platforms.map((p) => (
          <Connection key={p} platform={p} connection={data[p]} />
        ))}
      </div>
    </>
  );
}

export function Schedule({
  platform,
  account,
  close,
}: {
  platform: Platform;
  account: Account;
  close: () => void;
}) {
  const [value, set] = useState(
    account.slots ?? { zone, days: [0, 1, 2, 3, 4], time: "18:00" },
  );
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  async function save() {
    wait(true);
    try {
      await send(
        "/automations/slots/" +
          platform +
          "?account=" +
          encodeURIComponent(account.id),
        value,
        "put",
      );
      notify("Weekly schedule saved");
      close();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal title={account.name + " · Posting times"} close={close} busy={busy}>
      <p>
        Choose the days and local time for future posts using the next available
        slot. Existing bookings stay in place.
      </p>
      <ToggleGroup
        type="multiple"
        className="segments day-picker"
        disabled={busy}
        aria-label="Posting days"
        value={value.days.map(String)}
        onValueChange={(d) => set({ ...value, days: d.map(Number) })}
      >
        {days.map((day, i) => (
          <ToggleGroupItem key={day} value={String(i)}>
            {day}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <label>
        Time · {value.zone}
        <Input
          type="time"
          disabled={busy}
          value={value.time}
          onChange={(e) => set({ ...value, time: e.target.value })}
        />
      </label>
      {error && <Problem message={error} />}
      <div className="row spread">
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button
          $primary
          disabled={busy || !value.time || !value.days.length}
          onClick={save}
        >
          {busy ? "Saving…" : "Save schedule"}
        </Button>
      </div>
    </Modal>
  );
}

function PlatformIcon({ platform }: { platform: Platform }) {
  const Icon = platform === "youtube" ? SquarePlay : Camera;
  return (
    <span className={"task-icon " + platform}>
      <Icon aria-hidden="true" />
      <span className="sr-only">{labels[platform]}</span>
    </span>
  );
}

export function Automations({ choose }: { choose: (flow: string) => void }) {
  const accounts = useAccounts();
  const status = useStatus().data;
  const jobs = useData<Entry[]>("/automations", 8000);
  const [platform, filter] = useState(""),
    [state, select] = useState("");
  const [setup, configure] = useState<Destination | null>(null);
  const [destination, filterAccount] = useState("");
  const [cancel, ask] = useState<Entry | null>(null),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  async function stop() {
    wait(true);
    try {
      await send("/automations/" + cancel!.id + "/cancel");
      ask(null);
      notify("Upload cancelled");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (jobs.error || accounts.error)
    return (
      <Problem
        message="Cannot load automations."
        retry={() => {
          void jobs.refetch();
          void accounts.refetch();
        }}
      />
    );
  if (!accounts.data || !jobs.data) return <Loading />;
  const connected = destinationsFor(accounts.data);
  const names = new Map<string, Set<string>>();
  function track(platform: Platform, name: string, id: string) {
    const key = platform + ":" + name;
    if (!names.has(key)) names.set(key, new Set());
    names.get(key)!.add(id);
  }
  for (const d of connected) track(d.platform, d.name, d.id);
  for (const j of jobs.data) track(j.platform, j.account, j.accountId);
  function displayName(platform: Platform, name: string, id: string) {
    return (names.get(platform + ":" + name)?.size ?? 0) > 1
      ? name + " · " + id
      : name;
  }
  const destinations = connected.map((d) => ({
    ...d,
    name: displayName(d.platform, d.name, d.id),
  }));
  const accountName = (j: Entry) =>
    displayName(j.platform, j.account, j.accountId);
  const filters = new Map(
    jobs.data.map((j) => [
      j.platform + ":" + j.accountId,
      labels[j.platform] + " · " + accountName(j),
    ]),
  );
  const shown = jobs.data.filter(
    (j) =>
      (!platform || j.platform === platform) &&
      (!destination || j.platform + ":" + j.accountId === destination) &&
      (!state || j.state === state),
  );
  return (
    <>
      <div className="posting-grid">
        <Card className="panel posting-panel">
          <h2>New post</h2>
          {flows.map((f) => (
            <Action
              key={f.id}
              variant="ghost"
              className="post-choice"
              aria-label={f.label}
              onClick={() => choose(f.id)}
            >
              <span className={"task-icon " + f.id}>
                <f.icon />
              </span>
              <span className="task-name">
                <strong>{f.label}</strong>
                <small>{f.description}</small>
              </span>
              <ChevronRight className="post-arrow" />
            </Action>
          ))}
        </Card>
        <Card className="panel posting-panel">
          <h2>Weekly schedules</h2>
          {destinations.length ? (
            destinations.map((item) => {
              const s = item.slots;
              return (
                <div className="posting-account" key={item.key}>
                  <PlatformIcon platform={item.platform} />
                  <div className="task-name">
                    <strong>{item.name}</strong>
                    <small>
                      {s
                        ? days.filter((_, i) => s.days.includes(i)).join(", ") +
                          " · " +
                          s.time +
                          " " +
                          s.zone
                        : "No posting times set"}
                    </small>
                  </div>
                  <Action
                    variant="outline"
                    size="sm"
                    onClick={() => configure(item)}
                    aria-label={
                      (s ? "Edit" : "Set") + " schedule for " + item.name
                    }
                  >
                    {s ? <Pencil /> : <CalendarPlus />}
                    <span>{s ? "Edit" : "Set schedule"}</span>
                  </Action>
                </div>
              );
            })
          ) : (
            <p className="connect-schedule">
              <Link to="/settings/connectors" className="textlink">
                Connect an account
              </Link>{" "}
              to set posting times.
            </p>
          )}
          <div className="posting-note">
            <WorkerStatus online={!!status?.worker} />
            <span>
              {status?.worker
                ? "Keep this Mac awake for uploads."
                : "Start the local worker to upload."}{" "}
              Posts over 15 minutes late need approval again.
            </span>
          </div>
        </Card>
      </div>
      {setup && (
        <Schedule
          platform={setup.platform}
          account={setup}
          close={() => configure(null)}
        />
      )}
      <div className="row spread auto-heading">
        <h2>Publishing jobs</h2>
        <div className="row">
          <Select
            label="Platform"
            value={platform}
            onChange={(v) => {
              filter(v);
              filterAccount("");
            }}
            items={[
              ["", "All platforms"],
              ["youtube", "YouTube"],
              ["instagram", "Instagram"],
            ]}
          />
          {filters.size > 1 && (
            <Select
              label="Account"
              value={destination}
              onChange={filterAccount}
              items={[
                ["", "All accounts"],
                ...Array.from(filters).filter(
                  ([key]) => !platform || key.startsWith(platform + ":"),
                ),
              ]}
            />
          )}
          <Select
            label="Status"
            value={state}
            onChange={select}
            items={[
              ["", "All statuses"],
              ["scheduled", "Scheduled"],
              ["queued", "Preparing"],
              ["running", "Uploading"],
              ["done", "Completed"],
              ["failed", "Needs attention"],
              ["cancelled", "Cancelled"],
            ]}
          />
        </div>
      </div>
      {!shown.length && (
        <Empty>
          {jobs.data.length
            ? "No uploads match these filters."
            : "Choose Upload on a clip to see its progress here."}{" "}
          <Link className="textlink" to="/projects">
            My projects →
          </Link>
        </Empty>
      )}
      {!!shown.length && (
        <div className="job-list">
          {shown.map((j) => (
            <Card className="panel publish-row" key={j.id}>
              <div className="task-row">
                <PlatformIcon platform={j.platform} />
                <div className="task-name">
                  <Link to={"/projects/" + j.project}>{j.title}</Link>
                  <small>
                    {accountName(j)} ·{" "}
                    {flows.find((f) => f.id === j.mode)?.label} ·{" "}
                    <JobTime date={j.at} />
                  </small>
                </div>
                <div className="row actions">
                  <JobStatus state={j.state} label={j.stage} />
                  {["queued", "scheduled"].includes(j.state) && (
                    <Action
                      variant="outline"
                      onClick={() => {
                        fail("");
                        ask(j);
                      }}
                    >
                      Cancel
                    </Action>
                  )}
                  {j.state === "done" && j.hasReceipt && (
                    <Link className="textlink" to={"/analytics?job=" + j.id}>
                      View performance
                    </Link>
                  )}
                  {j.result?.url && (
                    <a
                      className="textlink"
                      target="_blank"
                      rel="noreferrer"
                      href={j.result.url}
                    >
                      View post <ArrowUpRight size={14} />
                    </a>
                  )}
                </div>
              </div>
              {j.error && <Problem message={j.error} />}
              {j.result?.warning && <p>{j.result.warning}</p>}
            </Card>
          ))}
        </div>
      )}
      {cancel && (
        <Modal title="Cancel this upload?" busy={busy} close={() => ask(null)}>
          <p>
            {cancel.title} · {accountName(cancel)}
          </p>
          <p>The clip and any other platform jobs will stay in place.</p>
          {error && <Problem message={error} />}
          <div className="row spread">
            <Button disabled={busy} onClick={() => ask(null)}>
              Keep upload
            </Button>
            <Button className="destructive" disabled={busy} onClick={stop}>
              {busy ? "Cancelling…" : "Cancel upload"}
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
