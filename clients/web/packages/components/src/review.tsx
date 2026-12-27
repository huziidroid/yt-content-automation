import { UploadClip } from "./upload";
import { ClipDetails } from "./clip-details";
import { Switch } from "@studio/ui/shadcn/switch";
import { useEffect } from "react";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Disclosure } from "@studio/ui";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import { Badge } from "@studio/ui/shadcn/badge";
import { Performance } from "./performance";
import { readSrt } from "@studio/utils/subtitles";
import { ProviderTools } from "./providers";
import { Cuts } from "./cuts";
import { Select } from "@studio/ui/select";
import { useLocation, Link, useParams, useNavigate } from "react-router";
import { useState, useRef } from "react";
import {
  ChevronLeft,
  SlidersHorizontal,
  Scissors,
  AudioLines,
  Check,
  X,
  PenLine,
  Play,
} from "lucide-react";
import { useData, useStatus, send, act, notify } from "@studio/core";
import {
  Title,
  Empty,
  Modal,
  Button,
  Loading,
  Pending,
  Problem,
} from "@studio/ui";
import { clock, active, media } from "@studio/utils";
import type { Detail, Draft } from "@studio/types";
import {
  Import,
  Watch,
  DeleteProject,
  useOptions,
  OptionsForm,
  visionAvailable,
  ClipSettings,
  musicOptions,
} from "./source";
import { JobRow, languages } from "./system";

function solo(current: HTMLVideoElement) {
  document.querySelectorAll("video").forEach((v) => {
    if (v !== current && !v.paused) v.pause();
  });
}

function ClipPreview({
  info,
  fallback,
}: {
  info: Draft["info"];
  fallback?: string;
}) {
  const player = useRef<HTMLVideoElement>(null);
  const [started, setStarted] = useState(false);
  const poster = info.poster || fallback;
  const showCover = !!info.poster && !started;
  return (
    <figure className="clip-preview">
      <video
        ref={player}
        controls={!showCover}
        playsInline
        preload={poster ? "none" : "metadata"}
        poster={poster ? media(poster) : undefined}
        aria-label={"Preview " + info.title}
        onPlay={(event) => {
          setStarted(true);
          solo(event.currentTarget);
        }}
        src={media(info.preview)}
      />
      {showCover && (
        <Action
          variant="ghost"
          aria-label={"Play clip · " + info.title}
          onClick={async () => {
            const video = player.current;
            if (!video) return;
            try {
              await video.play();
              video.focus();
            } catch (error) {
              if (error instanceof DOMException && error.name === "AbortError")
                return;
              setStarted(false);
              notify(
                "Couldn’t play this preview. Check that the video is still available.",
              );
            }
          }}
        >
          <Play fill="currentColor" />
        </Action>
      )}
    </figure>
  );
}

export function Review() {
  const { id } = useParams();
  const navigateTo = useNavigate();
  const defaults = useOptions();
  const route = useLocation();

  const { data: p, error, refetch } = useData<Detail>("/projects/" + id);
  const [showCuts, setShowCuts] = useState(location.hash.startsWith("#clip="));
  const [configure, setConfigure] = useState(false);
  const [attaching, setAttaching] = useState(false);
  const [watching, watch] = useState(false),
    [deleting, del] = useState(false);
  const [editing, setEditing] = useState(false);
  const [filter, setFilter] = useState("all"),
    [sort, setSort] = useState("editorial");
  const [previous, selectRun] = useState("");
  const [configOpen, setConfigOpen] = useState<boolean | null>(null);
  const original = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (configOpen === false) original.current?.pause();
  }, [configOpen]);
  if (error) return <Problem message="Project unavailable." retry={refetch} />;
  if (!p) return <Loading />;
  const latest =
    p.jobs.find((j) => j.kind === "clip" && j.state === "done")?.id ??
    p.drafts[0]?.job;
  const options = {
    ...defaults,
    ...(route.state?.options || {}),
    ...p.generation?.options,
  };
  const runs = [
    ...new Set([...(latest ? [latest] : []), ...p.drafts.map((d) => d.job)]),
  ];
  const selected = runs.includes(previous) ? previous : latest;
  const run = p.drafts.filter((d) => d.job === selected);
  const { skipped, localRanker, rankLanguage, watchTieBreak, watchRanking } =
    p.jobs.find((j) => j.id === selected)?.result ?? {};
  const recommendations =
    p.jobs
      .flatMap((j) => (j.result?.ranking ? [j.result.ranking] : []))
      .find((rows) => rows.some((r) => run.some((d) => d.id === r.id))) || [];
  const order = (id: string) =>
    recommendations.findIndex((row) => row.id === id) + 1 || 100;
  const drafts = run
    .filter((d) => filter === "all" || filter === d.decision)
    .sort((a, b) =>
      sort === "gemini"
        ? order(a.id) - order(b.id)
        : sort === "editorial" && a.info.editorialOrder && b.info.editorialOrder
          ? a.info.editorialOrder - b.info.editorialOrder
          : sort === "score" || sort === "editorial"
            ? b.info.score - a.info.score
            : a.info.start - b.info.start,
    );
  const generating = p.jobs.some((j) => j.kind === "clip" && active(j.state));
  function context(d: Draft, at = Math.max(0, d.info.start - 4)) {
    if (original.current) {
      setConfigOpen(true);
      original.current.currentTime = at;
      requestAnimationFrame(() => {
        original.current?.focus({ preventScroll: true });
        original.current?.scrollIntoView({ block: "center" });
      });
      void original.current
        .play()
        .catch(() => notify("Playback interrupted. Press play to retry."));
    }
  }
  return (
    <>
      <Link to="/projects" className="textlink review-back">
        <ChevronLeft size={15} />
        My projects
      </Link>
      <Title
        text={p.title}
        sub={
          p.origin?.info.creator ||
          (p.filename !== p.title ? p.filename : undefined)
        }
      >
        <div className="row actions">
          <Button onClick={() => del(true)} className="destructive">
            Delete project
          </Button>
          <Button onClick={() => setEditing(true)}>
            <SlidersHorizontal size={16} />
            Project details
          </Button>
        </div>
      </Title>
      {p.media && (!p.media.audio || p.media.sound === "silent") && (
        <div className="panel row spread">
          <div>
            <h3>
              {p.media.audio ? "Silent audio track" : "No original sound"}
            </h3>
            <p>
              Open Edit clip → Sound &amp; voiceover to add music or narration.
            </p>
            {p.canRecover && (
              <p>
                Check the original link and regenerate in a separate project.
                Existing edits stay here.
              </p>
            )}
          </div>
          {p.canRecover && (
            <Action
              disabled={attaching}
              variant="outline"
              onClick={() =>
                act(async () => {
                  setAttaching(true);
                  try {
                    const next = await send<{ project: string }>(
                      "/projects/" + p.id + "/restore-audio",
                    );
                    navigateTo("/projects/" + next.project);
                  } finally {
                    setAttaching(false);
                  }
                })
              }
            >
              <AudioLines size={16} />
              {attaching ? "Checking…" : "Restore audio"}
            </Action>
          )}
        </div>
      )}
      {deleting && <DeleteProject p={p} close={() => del(false)} />}
      {watching && p.origin && (
        <Watch video={p.origin.info} close={() => watch(false)} />
      )}
      {editing && <ProjectDetails p={p} close={() => setEditing(false)} />}
      {p.origin && (
        <div className="panel row source-banner">
          {(p.media?.cover || p.origin.info.image) && (
            <img
              alt=""
              referrerPolicy="no-referrer"
              src={p.media?.cover ? media(p.media.cover) : p.origin.info.image}
            />
          )}
          <div>
            {p.origin.info.music || (p.media && !p.media.audio) ? (
              <span className="tag">Video only · No audio</span>
            ) : (
              <Action
                variant="ghost"
                className="textlink"
                onClick={() => watch(true)}
              >
                Play original
              </Action>
            )}
            <p>
              {p.origin.info.creator}{" "}
              {p.origin.info.duration
                ? " · " + clock(p.origin.info.duration)
                : ""}{" "}
              · {p.rights}
            </p>
            {p.asset &&
              (p.rights === "Personal review" ||
                (p.linked && p.media?.audio && !p.audio_cleared)) && (
                <Action
                  variant="ghost"
                  className="textlink"
                  onClick={() => setEditing(true)}
                >
                  Confirm permission before export →
                </Action>
              )}
          </div>
          {p.origin.url.startsWith("https://www.youtube.com/watch?") && (
            <Performance source={p.origin.id} />
          )}
        </div>
      )}
      {p.origin && !p.asset && !p.jobs.some((j) => active(j.state)) && (
        <div className="panel row spread">
          <div>
            <h3>Generate clips from this video</h3>
            <p>
              Downloads this video to your Mac for automatic editing. Only use
              footage you have permission to download and edit.
            </p>
          </div>
          <Button $primary onClick={() => setConfigure(true)}>
            <Scissors size={16} /> Get clips
          </Button>
          {configure && (
            <ClipSettings
              initial={options}
              source={p.title}
              silent={!!p.origin.info.music}
              close={() => setConfigure(false)}
              confirm={async (next) => {
                await send(
                  "/projects/" + p.id + "/clip?key=" + crypto.randomUUID(),
                  next,
                );
              }}
            />
          )}
        </div>
      )}
      {p.cuts?.length ? (
        <Disclosure
          className="run-config"
          open={showCuts}
          onOpenChange={setShowCuts}
          title={<>Saved player bookmarks</>}
        >
          {showCuts && <Cuts key={p.id} p={p} />}
        </Disclosure>
      ) : null}
      {!p.media &&
        !p.origin &&
        !p.jobs.some((j) => j.kind === "download" || active(j.state)) && (
          <Import pid={id} />
        )}
      {p.generation && (
        <div className="run-summary">
          <b>
            {generating
              ? "Generating"
              : p.generation.state === "cancelled"
                ? "Cancelled settings"
                : p.generation.state === "failed"
                  ? "Last attempt"
                  : "Last settings"}
          </b>
          <span>
            {p.generation.profileVersion &&
              "Profile v" + p.generation.profileVersion + " · "}
            {options.genre} · {options.quality} · Up to {options.limit} clips ·
            ~{options.length}s · {options.ratio} ·{" "}
            {options.framing === "blur"
              ? "Blurred background"
              : options.framing}
          </span>
          <span>
            {options.language === "auto"
              ? "Auto-detect" + (p.generation.spoken === "hi" ? " (Hindi)" : "")
              : options.language === "hi"
                ? "Hindi"
                : options.language === "en"
                  ? "English"
                  : "Visual only"}{" "}
            ·{" "}
            {!options.captions
              ? "No captions"
              : options.captionLanguage === "en"
                ? "English captions"
                : options.captionLanguage === "roman"
                  ? "Roman Hindi"
                  : p.generation.corrected
                    ? "Imported SRT"
                    : "Original captions"}
          </span>
        </div>
      )}
      {p.media?.loopSeconds && (
        <p className="editor-note">
          This source repeats about every {p.media.loopSeconds.toFixed(1)}{" "}
          seconds. New runs use one cycle, so you may get fewer clips. Earlier
          runs remain available.
        </p>
      )}
      {p.media && (
        <Disclosure
          className="run-config"
          keepMounted
          open={configOpen ?? (!run.length && !generating)}
          onOpenChange={setConfigOpen}
          title={<>Original video & clip settings</>}
        >
          <div className="split">
            <video
              controls
              preload="metadata"
              onPlay={(e) => solo(e.currentTarget)}
              ref={original}
              poster={media(p.media.cover)}
              src={media(p.media.playback)}
            />
            <Generate
              key={p.id}
              p={p}
              submitted={() => {
                original.current?.pause();
                setConfigOpen(null);
                selectRun("");
                setFilter("all");
                setSort("editorial");
              }}
            />
          </div>
        </Disclosure>
      )}
      {p.jobs
        .filter(
          (j) => active(j.state) || (j === p.jobs[0] && j.state !== "done"),
        )
        .map((j) => (
          <JobRow key={j.id} job={j} />
        ))}
      {p.media && (
        <>
          <div className="row spread section">
            <h2>
              Suggested clips{" "}
              {run.length > 0 && (
                <Badge variant="secondary">{run.length}</Badge>
              )}
            </h2>
            {runs.length > 1 && (
              <Select
                label="Generation"
                value={selected || ""}
                items={runs.map((job, i) => {
                  const created = p.jobs.find((j) => j.id === job)?.created;
                  return [
                    job,
                    (job === latest ? "Latest" : "Earlier " + i) +
                      (created
                        ? " · " + new Date(created).toLocaleString()
                        : ""),
                  ];
                })}
                onChange={(v) => {
                  selectRun(v === latest ? "" : v);
                  setFilter("all");
                  setSort("editorial");
                }}
              />
            )}
          </div>
          {watchTieBreak && (
            <p className="hint">
              <strong>Watch data</strong> broke a close tie for this audience.
            </p>
          )}
          {watchRanking?.ready && (
            <p className="hint">
              <strong>Watch data · </strong>
              {watchRanking.changed
                ? "This audience’s watch history changed the order of the clips."
                : "Watch data didn’t change the order."}
            </p>
          )}
          {localRanker && !watchTieBreak && !watchRanking?.changed && (
            <p className="hint">
              <strong>Local ranking · </strong>
              {rankLanguage === "auto"
                ? "Language unclear. Choose a spoken language in Clip settings to use your local model."
                : localRanker.changed
                  ? "Your reviews moved a closely matched clip up the list."
                  : localRanker.ready
                    ? "Your model kept its original order."
                    : localRanker.recordings < localRanker.minimum
                      ? `${localRanker.recordings} of ${localRanker.minimum} matching recordings before this run. Keep and reject different clips from the same recording to teach Studio.`
                      : "Standard order kept. The model needs to match three of your last four choices and outperform the usual order."}
            </p>
          )}
          {!!skipped && (
            <p>
              Skipped {skipped} {skipped === 1 ? "moment" : "moments"} with
              missing translations or failed preview checks. Try a continuous
              cut with original captions.
            </p>
          )}
          {run.length > 0 && (
            <div className="row spread review-tools">
              <ToggleGroup
                type="single"
                aria-label="Clip status"
                className="segments"
                value={filter}
                onValueChange={(v) => v && setFilter(v)}
              >
                {[
                  ["all", "All clips"],
                  ["keep", "Kept"],
                  ["reject", "Rejected"],
                ].map(([k, t]) => (
                  <ToggleGroupItem key={k} value={k}>
                    {t} ·{" "}
                    {k === "all"
                      ? run.length
                      : run.filter((d) => d.decision === k).length}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
              <ExportKept
                project={p.id}
                kept={run.filter((d) => d.decision === "keep")}
              />
              <Select
                label="Sort by"
                items={[
                  ["editorial", "Editor’s picks"],
                  ["score", "Highest score"],
                  ...(recommendations.length
                    ? [["gemini", "Gemini review"] as [string, string]]
                    : []),
                  ["time", "Source order"],
                ]}
                value={sort}
                onChange={setSort}
              />
            </div>
          )}
          {drafts.length ? (
            <div className="drafts">
              {drafts.map((d, i) => (
                <article className="panel draft" key={d.id}>
                  {d.info.previewJob ? (
                    p.jobs.some(
                      (j) => j.id === d.info.previewJob && active(j.state),
                    ) ? (
                      <Pending>Updating clip preview…</Pending>
                    ) : (
                      <p role="alert">
                        Edit saved. Preview unavailable.{" "}
                        <Link to="/settings/queue">Check the queue</Link>
                      </p>
                    )
                  ) : (
                    <ClipPreview
                      key={d.info.preview}
                      info={d.info}
                      fallback={i >= 3 ? p.media!.cover : undefined}
                    />
                  )}
                  <div>
                    <div className="row spread">
                      <strong className="violet">
                        {clock(d.info.start)} – {clock(d.info.end)}
                      </strong>
                      <span
                        className="tag"
                        title="Editorial estimate based on speech breaks, opening, ending, motion and length."
                      >
                        Score {d.info.score}/100
                      </span>
                    </div>
                    <h3>{d.info.title}</h3>
                    {d.info.revision && (
                      <Badge variant="secondary">Edited</Badge>
                    )}
                    {!d.info.previewJob && (
                      <ClipDetails
                        key={d.info.preview}
                        draft={d}
                        onWatch={(at) => context(d, at)}
                        recommendation={recommendations.find(
                          (r) => r.id === d.id,
                        )}
                        rank={order(d.id)}
                      />
                    )}
                    <div className="row actions">
                      <Link className="new" to={"edit?draft=" + d.id}>
                        <PenLine size={15} />
                        Edit clip
                      </Link>
                      <UploadClip draft={d} />
                      {["keep", "reject"].map((k) => (
                        <Action
                          variant="ghost"
                          key={k}
                          aria-pressed={d.decision === k}
                          title={k === "keep" ? "Keep clip" : "Reject clip"}
                          aria-label={k}
                          className={
                            "iconbtn " + (d.decision === k ? "chosen" : "")
                          }
                          onClick={() =>
                            act(() =>
                              send(
                                "/drafts/" +
                                  d.id +
                                  "?decision=" +
                                  (d.decision === k ? "review" : k),
                                {},
                                "patch",
                              ),
                            )
                          }
                        >
                          {k === "keep" ? <Check /> : <X />}
                        </Action>
                      ))}
                    </div>
                    {["keep", "reject"].includes(d.decision) && (
                      <Select
                        label={
                          d.decision === "keep"
                            ? "What worked? (optional)"
                            : "What needs work? (optional)"
                        }
                        items={[
                          ["", "No reason selected"],
                          ["opening", "Opening"],
                          ["context", "Context"],
                          ["ending", "Ending"],
                          ["captions", "Captions"],
                          ["framing", "Framing"],
                          ["pace", "Pacing"],
                          ["repeat", "Repetition"],
                          ["audience", "Audience fit"],
                        ]}
                        value={d.info.reviewReason || ""}
                        onChange={(reason) =>
                          act(() =>
                            send(
                              "/drafts/" +
                                d.id +
                                "?" +
                                new URLSearchParams({
                                  decision: d.decision,
                                  reason,
                                }),
                              {},
                              "patch",
                            ),
                          )
                        }
                      />
                    )}
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty>
              {run.length
                ? "No clips in this filter."
                : generating
                  ? "Finding moments on this Mac…"
                  : latest
                    ? "No strong moments found. Adjust the length or select a range manually."
                    : "Generate clips to see ranked moments here."}
            </Empty>
          )}
          {!!p.revisions.length && (
            <>
              <h2 className="section">Edit history</h2>
              {p.revisions.map((r) => (
                <Link
                  className="panel row spread"
                  key={r.id}
                  to={"edit?revision=" + r.id}
                >
                  <span>{r.name}</span>
                  <span>{new Date(r.created).toLocaleString()}</span>
                </Link>
              ))}
            </>
          )}
          <ProviderTools key={p.id} p={p} drafts={run} />
          {p.jobs.some((j) => j.result?.video) && (
            <h2 className="section">Exports</h2>
          )}
          {p.jobs
            .filter((j) => j.result?.video)
            .map((j) => (
              <JobRow job={j} key={j.id} />
            ))}
        </>
      )}
    </>
  );
}
function ExportKept({ project, kept }: { project: string; kept: Draft[] }) {
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const navigate = useNavigate();
  if (!kept.length) return null;
  async function start() {
    wait(true);
    fail("");
    try {
      await send("/projects/" + project + "/export-kept", {
        drafts: kept.map((d) => d.id),
      });
      navigate("/settings/queue");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <div>
      <Button $primary disabled={busy} onClick={start}>
        {busy ? (
          <Pending>Queueing…</Pending>
        ) : (
          "Export kept previews (" + kept.length + ")"
        )}
      </Button>
      {error && <Problem message={error} />}
    </div>
  );
}

function Generate({ p, submitted }: { p: Detail; submitted: () => void }) {
  const status = useStatus().data;
  const navigateTo = useNavigate();
  const defaults = useOptions();
  const [custom, setCustom] = useState<typeof defaults | null>(null),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  const subtitleFile = useRef<HTMLInputElement>(null);
  const [subtitles, setSubtitles] = useState<File | null>(null);
  const last = { ...defaults, ...p.generation?.options };
  const choice = custom || (p.origin?.info.music ? musicOptions(last) : last);
  const options = {
    ...choice,
    editorial: !!status?.editorial && choice.editorial,
    vision: visionAvailable(status, choice.quality) && choice.vision,
    captionLanguage: subtitles ? "source" : choice.captionLanguage,
  };
  const running = p.jobs.some((j) => j.kind === "clip" && active(j.state));
  return (
    <div className="panel">
      <h2 className="row">
        <Scissors />
        Find moments
      </h2>
      {running && (
        <p className="hint">
          Changes apply to the next generation. Cancel the current job to
          restart immediately.
        </p>
      )}
      {choice.vision && status && !visionAvailable(status, choice.quality) && (
        <p className="hint">
          Scene model unavailable. Using local motion and face analysis instead.
        </p>
      )}
      <OptionsForm value={options} change={setCustom} corrected={!!subtitles} />
      {p.generation?.corrected && !subtitles && (
        <p className="hint">
          The last run used an SRT. Choose it again to reuse those captions.
        </p>
      )}
      {options.language !== "off" && (
        <div className="row srt-file">
          <Input
            ref={subtitleFile}
            hidden
            type="file"
            accept=".srt"
            onChange={(e) => {
              setSubtitles(e.target.files?.[0] ?? null);
              e.target.value = "";
              fail("");
            }}
          />
          <Button onClick={() => subtitleFile.current?.click()}>
            {subtitles
              ? "Replace " + subtitles.name
              : "Use corrected SRT for clip selection"}
          </Button>
          {subtitles && (
            <Button
              onClick={() => {
                setSubtitles(null);
                fail("");
              }}
            >
              Remove
            </Button>
          )}
        </div>
      )}
      <div className="row actions">
        <Button
          $primary
          disabled={busy || running || !status?.worker || !status.ffmpeg}
          onClick={async () => {
            wait(true);
            fail("");
            try {
              const file = options.language === "off" ? null : subtitles;
              if (file && file.size > 1000000)
                throw new Error("Choose an SRT smaller than 1 MB.");
              const corrected = file
                ? readSrt(await file.text(), p.media!.duration)
                : [];
              if (
                corrected.length > 10000 ||
                corrected.some((c) => c.text.length > 1024)
              )
                throw new Error(
                  "Use up to 10,000 subtitles of 1,024 characters each.",
                );
              await send(
                "/projects/" + p.id + "/clip?key=" + crypto.randomUUID(),
                { ...options, corrected },
              );
              submitted();
              setCustom(null);
            } catch (e) {
              fail((e as Error).message);
            } finally {
              wait(false);
            }
          }}
        >
          {busy || running ? <Pending>Generating…</Pending> : "Generate clips"}
        </Button>
        <Link className="textlink" to="edit">
          Trim manually
        </Link>
      </div>
      {error && <Problem message={error} />}
      {status && (!status.worker || !status.ffmpeg) && (
        <Problem message="Start the local worker and check FFmpeg in Settings → System." />
      )}
    </div>
  );
}

function ProjectDetails({ p, close }: { p: Detail; close: () => void }) {
  const [title, name] = useState(p.title),
    [credit, setCredit] = useState(p.credit),
    [rights, setRights] = useState(p.rights),
    [audioCleared, setAudioCleared] = useState(!!p.audio_cleared);
  const navigate = useNavigate();
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  async function save(archived: boolean) {
    wait(true);
    fail("");
    try {
      await send(
        "/projects/" + p.id,
        { title, credit, rights, archived, audio_cleared: audioCleared },
        "patch",
      );
      close();
      if (archived) navigate("/projects");
      notify("Project saved");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal title="Project details" close={close}>
      <label>
        Project name
        <Input
          maxLength={180}
          value={title}
          onChange={(e) => name(e.target.value)}
        />
      </label>
      <label>
        Attribution
        <Input value={credit} onChange={(e) => setCredit(e.target.value)} />
      </label>
      <Select
        label="Source permissions"
        value={rights}
        items={[
          "Personal review",
          "I own this recording",
          "Licensed for editing",
          "Public domain",
        ]}
        onChange={(value) => {
          setRights(value);
          if (value === "Personal review") setAudioCleared(false);
        }}
      />
      {p.linked && p.media?.audio && rights !== "Personal review" && (
        <label className="row">
          <Switch
            aria-label="Original audio rights"
            checked={audioCleared}
            onCheckedChange={setAudioCleared}
          />
          I have permission to use the original audio, including any music.
        </label>
      )}
      <p>
        Confirm rights for the footage and each audio track. Attribution and
        editing alone do not prevent copyright claims.
      </p>
      <div className="row spread">
        <Button disabled={busy} onClick={() => save(!p.archived)}>
          {p.archived ? "Restore" : "Archive"}
        </Button>
        <Button
          $primary
          disabled={busy || !title.trim()}
          onClick={() => save(p.archived)}
        >
          {busy ? <Pending>Saving…</Pending> : "Save changes"}
        </Button>
      </div>
      {error && <Problem message={error} />}
    </Modal>
  );
}
