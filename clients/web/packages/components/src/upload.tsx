import { useState, useRef } from "react";
import { Link } from "react-router";
import { CloudUpload, Check, ArrowUpRight } from "lucide-react";
import { useProjects, useData, send } from "@studio/core";
import type { Detail, Draft } from "@studio/types";
import { media } from "@studio/utils";
import {
  Modal,
  Button,
  Problem,
  Pending,
  Disclosure,
  Loading,
} from "@studio/ui";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Select } from "@studio/ui/select";
import { Input } from "@studio/ui/shadcn/input";
import { Textarea } from "@studio/ui/shadcn/textarea";
import { Switch } from "@studio/ui/shadcn/switch";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import {
  flows,
  platforms,
  useAccounts,
  zone,
  Schedule,
  type Accounts,
  type Platform,
  destinationsFor,
  type Destination,
} from "./automations";

export function ChooseUpload({
  mode,
  close,
}: {
  mode: string;
  close: () => void;
}) {
  const projects = useProjects();
  const [project, setProject] = useState("");
  const [draft, pick] = useState<Draft | null>(null);
  const detail = useData<Detail>(project ? "/projects/" + project : "");
  if (draft)
    return <UploadDialog draft={draft} initialMode={mode} close={close} />;
  const list = projects.data?.filter((p) => p.asset && !p.archived) ?? [];
  const clips =
    detail.data?.drafts.filter(
      (d) => d.decision !== "reject" && !d.info.previewJob,
    ) ?? [];
  return (
    <Modal title={flows.find((f) => f.id === mode)!.label} close={close}>
      {projects.error || detail.error ? (
        <Problem message="Could not load clips. Reopen the project to check its status." />
      ) : !projects.data ? (
        <Loading />
      ) : list.length === 0 ? (
        <Link to="/projects" className="textlink">
          Create clips in a project first →
        </Link>
      ) : (
        <>
          <Select
            label="Project"
            value={project}
            items={[
              ["", "Choose a project"],
              ...list.map((p) => [p.id, p.title] as [string, string]),
            ]}
            onChange={setProject}
          />
          {project &&
            (!detail.data ? (
              <Loading />
            ) : !clips.length ? (
              <p>No ready clips in this project.</p>
            ) : (
              clips.map((d) => (
                <Action
                  className="choose-post"
                  key={d.id}
                  variant="outline"
                  onClick={() => pick(d)}
                >
                  {d.info.poster && <img alt="" src={media(d.info.poster)} />}
                  <span>
                    {d.info.title}
                    <br />
                    {Math.round(d.info.start)}s – {Math.round(d.info.end)}s{" "}
                    {d.info.revision ? "· Edited" : ""}
                  </span>
                </Action>
              ))
            ))}
        </>
      )}
    </Modal>
  );
}
type Props = {
  initialMode?: string;
  draft: Draft;
  title?: string;
  preferred?: string;
};
export function UploadClip(props: Props) {
  const [open, show] = useState(false);
  if (props.draft.decision === "reject" || props.draft.info.previewJob)
    return null;
  return (
    <>
      <Action
        variant="outline"
        onClick={() => {
          document.querySelectorAll("video").forEach((v) => v.pause());
          show(true);
        }}
      >
        <CloudUpload />
        Upload
      </Action>
      {open && <UploadDialog {...props} close={() => show(false)} />}
    </>
  );
}

function UploadDialog(props: Props & { close: () => void }) {
  const { data, error, refetch } = useAccounts();
  const [busy, wait] = useState(false);
  const [done, finish] = useState(false);
  return (
    <Modal
      title={done ? "Upload queued" : "Upload clip"}
      close={() => {
        if (!busy) props.close();
      }}
    >
      {done ? (
        <>
          <p>
            Track each account in Automations. Changes to this clip won’t change
            an approved upload.
          </p>
          <div className="row spread">
            <Button onClick={props.close}>Done</Button>
            <Link className="new" to="/settings/automations">
              View jobs <ArrowUpRight size={16} />
            </Link>
          </div>
        </>
      ) : error ? (
        <Problem message="Cannot check your accounts." retry={refetch} />
      ) : !data ? (
        <Loading />
      ) : !platforms.some((p) => data[p].accounts.length) ? (
        <>
          <p>
            Connect a YouTube channel or Instagram professional account to
            upload this clip. Your clip stays on this Mac until you confirm.
          </p>
          <div className="row spread">
            <Button onClick={props.close}>Cancel</Button>
            <Link className="new" to="/settings/connectors">
              Connect an account →
            </Link>
          </div>
        </>
      ) : (
        <Composer
          {...props}
          data={data}
          busy={busy}
          wait={wait}
          done={() => finish(true)}
        />
      )}
    </Modal>
  );
}

function Composer({
  initialMode,
  draft,
  title,
  preferred,
  data,
  close,
  busy,
  wait,
  done,
}: Props & {
  data: Accounts;
  close: () => void;
  busy: boolean;
  wait: (v: boolean) => void;
  done: () => void;
}) {
  const { info } = draft;
  const options = destinationsFor(data);
  const [request] = useState(() => crypto.randomUUID());
  const [destinations, set] = useState<string[]>(() => {
    const initial = options.find(
      (item) => item.platform === (preferred || "youtube"),
    );
    return initial ? [initial.key] : [];
  });
  const selected = options.filter((item) => destinations.includes(item.key));
  const stale = selected.length !== destinations.length;
  const names = (platform: Platform) =>
    selected
      .filter((item) => item.platform === platform)
      .map((item) => item.name)
      .join(", ");
  const [mode, choose] = useState(initialMode || "now"),
    [when, time] = useState("");
  const [setup, configure] = useState<Destination | null>(null);
  const [headline, rename] = useState(title || info.title);
  const [description, describe] = useState(
    info.captionsByPlatform?.youtube || info.socialCaption || "",
  );
  const [caption, write] = useState(() => {
    const text = info.captionsByPlatform?.instagram || info.socialCaption || "";
    return text.startsWith(info.title)
      ? headline + text.slice(info.title.length)
      : text;
  });
  const [privacy, visibility] = useState("private"),
    [audience, select] = useState("");
  const [synthetic, disclose] = useState(false),
    [notify, announce] = useState(false),
    [thumbnail, cover] = useState(!!info.thumbnail);
  const [feed, share] = useState(true),
    [frame, pick] = useState(0);
  const [error, fail] = useState("");
  const warnings = [
    ...new Set(
      [
        ...(info.checks ?? []),
        info.postNotice,
        info.visualWarning,
        info.speakerWarning,
      ].filter(Boolean),
    ),
  ];
  const fingerprint = JSON.stringify([
    draft.id,
    info.revision,
    headline,
    description,
    caption,
    destinations,
    frame,
    thumbnail,
    privacy,
    audience,
    feed,
    synthetic,
    notify,
    mode,
    when,
    warnings,
  ]);
  const [confirmed, confirm] = useState("");
  const reviewed = confirmed === fingerprint;
  const player = useRef<HTMLVideoElement>(null);
  const yt = selected.some((item) => item.platform === "youtube"),
    ig = selected.some((item) => item.platform === "instagram");
  const missing = selected.filter((item) => !item.slots);
  const dayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  async function submit() {
    if (busy || stale || !selected.length) return;
    fail("");
    if (yt && !audience) {
      fail("Choose who this video is made for on YouTube.");
      return;
    }
    if (
      mode === "schedule" &&
      (!when || new Date(when).getTime() <= Date.now())
    ) {
      fail("Choose a future upload time.");
      return;
    }
    wait(true);
    try {
      await send("/automations/clips/" + draft.id, {
        request,
        revision: info.revision,
        reviewed,
        mode,
        at: mode === "schedule" ? new Date(when).toISOString() : null,
        targets: selected.map(({ platform: p, id }) =>
          p === "youtube"
            ? {
                platform: p,
                account: id,
                title: headline.trim(),
                caption: description,
                privacy,
                kids: audience === "kids",
                synthetic,
                notify,
                thumbnail,
              }
            : {
                platform: p,
                account: id,
                title: info.title,
                caption,
                privacy: "public",
                frame,
                feed,
              },
        ),
      });
      done();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <div className="publish-form" inert={busy}>
        <div className="row spread">
          <h3>Destinations · {selected.length} selected</h3>
          <Link className="textlink" to="/settings/connectors">
            Manage accounts{" "}
          </Link>
        </div>
        <ToggleGroup
          type="multiple"
          aria-label="Upload destinations"
          className="segments destinations"
          value={destinations}
          onValueChange={set}
        >
          {options.map((item) => (
            <ToggleGroupItem value={item.key} key={item.key}>
              {destinations.includes(item.key) && <Check size={14} />}
              {item.platform === "youtube" ? "YouTube" : "Instagram"} ·{" "}
              {item.name}
              {options.some(
                (o) => o.key !== item.key && o.name === item.name,
              ) && " · " + item.id}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        {stale && (
          <Problem message="A selected account was disconnected. Close this window and review your destinations again." />
        )}
        {selected.length > 1 && (
          <p className="hint">
            Each account gets a separate job. Accounts on the same platform
            share the settings below.
          </p>
        )}
        {!destinations.length && (
          <p>
            Choose a connected destination above. TikTok currently supports copy
            only.
          </p>
        )}
        <div className="publish-preview">
          <video
            ref={player}
            playsInline
            controls
            preload="metadata"
            src={media(info.preview)}
          />
          <div>
            <strong>{info.title}</strong>
            <p>
              Uses the {info.revision ? "saved edit" : "reviewed clip"} shown
              here. Future edits won’t change the upload.
            </p>
            {ig && (
              <>
                <Action
                  variant="outline"
                  onClick={() => {
                    const v = player.current;
                    if (v) {
                      v.pause();
                      pick(Math.floor(1000 * v.currentTime));
                    }
                  }}
                >
                  Use current frame for Reels
                </Action>
                <p>Reel cover · {(frame / 1000).toFixed(1)}s</p>
              </>
            )}
          </div>
        </div>

        {yt && (
          <section>
            <h3>YouTube · {names("youtube")}</h3>
            {info.headlines && info.headlines.length > 1 && (
              <Select
                label="Suggested title"
                items={[
                  ["", "Custom title"],
                  ...info.headlines.map((h) => h.title),
                ]}
                value={
                  info.headlines.some((h) => h.title === headline)
                    ? headline
                    : ""
                }
                onChange={(v) => rename(v)}
              />
            )}
            <label>
              Title
              <Input
                value={headline}
                maxLength={100}
                onChange={(e) => rename(e.target.value)}
              />
            </label>
            <label>
              Description
              <Textarea
                rows={3}
                value={description}
                maxLength={5000}
                onChange={(e) => describe(e.target.value)}
              />
            </label>
            <div className="publish-fields">
              <Select
                label="Visibility"
                value={privacy}
                onChange={visibility}
                items={[
                  ["private", "Private"],
                  ["unlisted", "Unlisted"],
                  ["public", "Public"],
                ]}
              />
              <Select
                label="Audience"
                value={audience}
                onChange={select}
                items={[
                  ["", "Choose audience"],
                  ["general", "Not made for kids"],
                  ["kids", "Made for kids"],
                ]}
              />
            </div>
            {info.thumbnail && (
              <label className="switch">
                {thumbnail && (
                  <img
                    src={media(info.thumbnail)}
                    alt="Selected Studio cover"
                  />
                )}
                Use Studio thumbnail if supported
                <Switch checked={thumbnail} onCheckedChange={cover} />
              </label>
            )}
            <Disclosure title={<>More YouTube options</>}>
              <label className="switch">
                Notify subscribers
                <Switch checked={notify} onCheckedChange={announce} />
              </label>
              <label className="switch">
                Contains realistic altered or synthetic media
                <Switch checked={synthetic} onCheckedChange={disclose} />
              </label>
            </Disclosure>
          </section>
        )}
        {ig && (
          <section>
            <h3>Instagram Reels · {names("instagram")}</h3>
            <label>
              Caption
              <Textarea
                value={caption}
                rows={4}
                maxLength={2200}
                onChange={(e) => write(e.target.value)}
              />
            </label>
            <label className="switch">
              Also share to feed
              <Switch checked={feed} onCheckedChange={share} />
            </label>
            <p>
              Instagram will publish this Reel publicly, even with feed sharing
              off.
            </p>
          </section>
        )}
        <section>
          <h3>When to upload</h3>
          <ToggleGroup
            type="single"
            aria-label="Upload time"
            className="segments destinations"
            value={mode}
            onValueChange={(v) => v && choose(v)}
          >
            {flows.map((f) => (
              <ToggleGroupItem value={f.id} key={f.id}>
                {f.label}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          {mode === "schedule" && (
            <label>
              Local time · {zone}
              <Input
                type="datetime-local"
                value={when}
                onChange={(e) => time(e.target.value)}
              />
            </label>
          )}
          {mode === "slot" &&
            selected.map((item) => {
              const s = item.slots;
              return (
                <Action
                  variant="outline"
                  key={item.key}
                  onClick={() => configure(item)}
                >
                  {item.name} ·{" "}
                  {s
                    ? s.days.map((d) => dayNames[d]).join(", ") +
                      " · " +
                      s.time +
                      " " +
                      s.zone
                    : "Set posting days"}
                </Action>
              );
            })}
          {mode !== "now" && (
            <p>
              Keep the Mac awake. This is when uploading begins. Platform
              processing can take longer.
            </p>
          )}
        </section>
        {warnings.length > 0 && (
          <section>
            <h3>Check before publishing</h3>
            <ul>
              {warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
            <label className="switch">
              <Switch
                checked={reviewed}
                onCheckedChange={(value) => confirm(value ? fingerprint : "")}
              />
              I reviewed the clip, captions and post details
            </label>
          </section>
        )}
      </div>
      {setup && (
        <Schedule
          platform={setup.platform}
          account={setup}
          close={() => configure(null)}
        />
      )}
      <div className="row spread publish-footer">
        {error && (
          <div style={{ width: "100%" }}>
            <Problem message={error} />
          </div>
        )}
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button
          $primary
          disabled={
            busy ||
            (warnings.length > 0 && !reviewed) ||
            stale ||
            !destinations.length ||
            (yt && !headline.trim()) ||
            (mode === "slot" && !!missing.length)
          }
          onClick={submit}
        >
          {!destinations.length
            ? "Choose a destination"
            : busy
              ? "Queueing…"
              : (mode === "now" ? "Upload" : "Schedule") +
                " · " +
                (ig
                  ? "Public Reel" + (yt ? " + " + privacy + " video" : "")
                  : "YouTube " + privacy) +
                (selected.length > 1
                  ? " · " + selected.length + " accounts"
                  : "")}
        </Button>
      </div>
    </>
  );
}
