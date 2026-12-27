import { useClipAudience } from "./analytics";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@studio/ui/shadcn/tabs";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Disclosure } from "@studio/ui";
import { Separator } from "@studio/ui/shadcn/separator";
import { Switch } from "@studio/ui/shadcn/switch";
import { Input } from "@studio/ui/shadcn/input";
import { useRef, useState, useEffect } from "react";
import { useNavigate, useLocation } from "react-router";
import {
  Play,
  Captions,
  WandSparkles,
  BrainCircuit,
  ArrowRight,
  Scissors,
  Upload,
  Link2,
  SlidersHorizontal,
  Trash2,
  Undo2,
} from "lucide-react";
import { Button, Pending, Problem, Modal } from "@studio/ui";
import { Select } from "@studio/ui/select";
import { VoiceSelect } from "./creator-voice";
import { send, notify, useStatus } from "@studio/core";
import type { Video, Project, Source } from "@studio/types";
import { clock } from "@studio/utils";

export function Player({
  video,
  start = 0,
  end,
}: {
  video: Video;
  start?: number;
  end?: number;
}) {
  if (video.music) return <p>Get clips to preview this video without audio.</p>;
  const url = new URL(video.url);
  const id = url.searchParams.get("v");
  const params = new URLSearchParams({
    playsinline: "1",
    rel: "0",
    start: String(start),
  });
  if (end) params.set("end", String(end));
  const src =
    id && /^[\w-]{11}$/.test(id)
      ? "https://www.youtube-nocookie.com/embed/" + id + "?" + params
      : "https://archive.org/embed/" +
        encodeURIComponent(url.pathname.split("/").pop() || "");
  return (
    <iframe
      className="embedded"
      src={src}
      title={"Play " + video.title}
      allowFullScreen
      allow="encrypted-media; picture-in-picture; fullscreen"
      referrerPolicy="strict-origin-when-cross-origin"
    />
  );
}

export function Watch({
  video,
  close,
  choose,
}: {
  video: Video;
  close: () => void;
  choose?: () => void;
}) {
  const [time, setTime] = useState<number | null>(null);
  return (
    <Modal title="Preview" close={close}>
      <Player
        video={video}
        start={time ?? 0}
        end={
          time === null
            ? undefined
            : Math.min(time + 30, video.duration || Infinity)
        }
      />
      <h3>{video.title}</h3>
      <p>
        {video.creator} {video.duration ? " · " + clock(video.duration) : ""}
      </p>
      {!video.music && !!video.chapters?.length && (
        <Disclosure title={<>Preview 30 seconds from a chapter</>}>
          <div className="chapter-list">
            {video.chapters.map((ch) => (
              <Action
                variant="ghost"
                key={ch.start}
                className={time === ch.start ? "chosen" : ""}
                onClick={() => setTime(ch.start)}
              >
                <Play size={14} />
                <time>{clock(ch.start)}</time>
                {ch.title}
              </Action>
            ))}
          </div>
        </Disclosure>
      )}
      {choose && (
        <Button $primary onClick={choose}>
          <Scissors size={16} />
          Get clips
        </Button>
      )}
    </Modal>
  );
}

export function useOptions() {
  const status = useStatus().data;
  return {
    language:
      status?.settings.language || status?.niche.profile.language || "auto",
    ratio: status?.settings.ratio || "9:16",
    length: Number(status?.settings.length || 60),
    genre: "Auto",
    quality: "balanced",
    master: false,
    storyMode: false,
    personalize: true,
    feedbackTarget: "auto",
    destination: "auto",
    fresh: false,
    limit: Number(status?.settings.limit || 3),
    captions: true,
    captionLanguage: "source",
    theme: status?.settings.theme || "classic",
    tighten: false,
    words: true,
    motion: status?.settings.motion || "pop",
    framing: "auto",
    creator: "",
    editorial: status?.editorial ?? false,
    vision: false,
    speaker: true,
    vocabulary: "",
    prompt: "",
  };
}
type Options = ReturnType<typeof useOptions>;

export function musicOptions(options: Options) {
  return {
    ...options,
    genre: "Music",
    master: false,
    storyMode: false,
    language: "off",
    captionLanguage: "source",
    tighten: false,
    speaker: false,
    editorial: false,
  };
}

export const captionThemes: [string, string][] = [
  ["classic", "Classic · clean sans"],
  ["impact", "Impact · heavy type"],
  ["editorial", "Editorial · serif"],
  ["boxed", "Boxed · high contrast"],
  ["spotlight", "Spotlight · single word"],
  ["newsroom", "Newsroom · three words"],
];

export function CaptionSample({
  theme,
  motion,
}: {
  theme: string;
  motion: string;
}) {
  return (
    <div
      className={"sample-caption " + theme}
      key={theme + motion}
      aria-label="Caption preview"
    >
      <span>
        {theme !== "spotlight" && "Find the "}
        <b className={motion === "none" ? "" : "spoken-word " + motion}>
          moment
        </b>
      </span>
    </div>
  );
}

function OutputOptions({
  value,
  set,
}: {
  value: Options;
  set: (patch: Partial<Options>) => void;
}) {
  return (
    <>
      <Select
        label="Target length"
        value={String(value.length)}
        items={[15, 20, 30, 45, 60, 90].map(
          (n) => [String(n), n + " seconds"] as [string, string],
        )}
        onChange={(n) => set({ length: +n })}
      />
      <Select
        label="Clip count"
        value={String(value.limit)}
        items={[1, 3, 5, 10].map(
          (n) => [String(n), "Up to " + n] as [string, string],
        )}
        onChange={(n) => set({ limit: +n })}
      />
      <Select
        label="Layout"
        value={value.ratio}
        items={[
          ["9:16", "9:16 · Vertical"],
          ["4:5", "4:5 · Feed"],
          ["1:1", "1:1 · Square"],
        ]}
        onChange={(ratio) => set({ ratio })}
      />
    </>
  );
}

export function visionAvailable(
  status: { vision?: boolean; studioVision?: boolean } | undefined,
  quality: Options["quality"],
) {
  return (
    quality !== "fast" &&
    !!(status?.vision || (quality === "studio" && status?.studioVision))
  );
}

export function OptionsForm({
  silent = false,
  corrected = false,
  value,
  change,
}: {
  silent?: boolean;
  corrected?: boolean;
  value: Options;
  change: (o: Options) => void;
}) {
  const status = useStatus().data;
  const hasVision = visionAvailable(status, value.quality);
  const set = (patch: Partial<Options>) => change({ ...value, ...patch });
  const [tab, setTab] = useState("setup");
  const currentTab =
    tab === "captions" && value.language === "off" ? "setup" : tab;
  const watch = value.feedbackTarget !== "off";
  const destination =
    watch && value.feedbackTarget !== "auto"
      ? value.feedbackTarget
      : value.destination;
  const audience = useClipAudience(destination);
  const showWatch = watch && !!audience.selected && !audience.hint;
  const review = value.personalize;
  const summary = value.prompt.trim()
    ? "Your topic takes priority"
    : review && showWatch
      ? "Your reviews + watch data"
      : review
        ? "Your reviews"
        : showWatch
          ? "Watch data"
          : "Standard ranking";
  const audienceSelect = (
    <Select
      label="Audience"
      items={audience.items}
      value={destination}
      onChange={(destination) =>
        set({ destination, feedbackTarget: watch ? "auto" : "off" })
      }
    />
  );
  return (
    <Tabs className="clip-tabs" value={currentTab} onValueChange={setTab}>
      <TabsList aria-label="Clip settings sections">
        <TabsTrigger value="setup">
          <SlidersHorizontal />
          Setup
        </TabsTrigger>
        {value.language !== "off" && (
          <TabsTrigger value="captions">
            <Captions />
            Captions
          </TabsTrigger>
        )}
        <TabsTrigger value="edit">
          <WandSparkles />
          Editing
        </TabsTrigger>
        <TabsTrigger value="learning">
          <BrainCircuit />
          Learning
        </TabsTrigger>
      </TabsList>
      <TabsContent value="setup">
        <section className="settings-block">
          <h3>Clip format</h3>
          <div className="generate">
            <OutputOptions value={value} set={set} />
            <Select
              label="Framing"
              items={[
                ["auto", "Automatic"],
                ["stage", "Close-up + wide shot"],
                ["fill", "Fill and crop"],
                ["blur", "Blurred background"],
                ["fit", "Fit full frame"],
              ]}
              value={value.framing}
              onChange={(framing) =>
                set({ framing, speaker: framing === "stage" || value.speaker })
              }
            />
          </div>
        </section>
        <section className="settings-block">
          <h3>Source &amp; audience</h3>
          <div className="generate">
            <Select
              label="Processing"
              items={[
                ["fast", "Fast · skip deep analysis"],
                ["balanced", "Balanced"],
                ["studio", "Studio · in-depth"],
              ]}
              value={value.quality}
              onChange={(quality) =>
                set({
                  quality,
                  vision:
                    quality === "studio" &&
                    !!(status?.vision || status?.studioVision),
                  editorial: quality !== "fast" && !!status?.editorial,
                  speaker: quality !== "fast",
                  master: quality === "studio" && value.genre !== "Music",
                })
              }
            />
            <Select
              disabled={silent}
              label="Content"
              value={value.genre}
              items={[
                ["Auto", "Auto-detect"],
                "Gaming",
                "Challenge",
                "Commentary",
                "Interview",
                "Podcast",
                "Comedy",
                "Sport",
                "Demonstration",
                "Music",
              ]}
              onChange={(genre) =>
                genre === "Music"
                  ? change(musicOptions(value))
                  : set({
                      genre,
                      language:
                        value.genre === "Music" ? "auto" : value.language,
                    })
              }
            />
            {value.genre !== "Music" && (
              <Select
                label="Spoken language"
                value={value.language}
                items={[
                  ["auto", "Auto-detect"],
                  ["en", "English"],
                  ["hi", "Hindi · Enhanced"],
                  ["off", "Visuals only"],
                ]}
                onChange={(language) =>
                  set({
                    language,
                    master: language !== "off" && value.master,
                    captionLanguage: ["en", "off"].includes(language)
                      ? "source"
                      : value.captionLanguage,
                  })
                }
              />
            )}
            {audienceSelect}
          </div>
        </section>
        <section className="settings-block">
          <label>
            {value.language === "off"
              ? "Find a visual moment · optional"
              : "Find a moment · optional"}
            <Input
              placeholder={
                value.language === "off"
                  ? "e.g. beach, ocean or sunset"
                  : "e.g. The biggest surprise in the video"
              }
              maxLength={240}
              value={value.prompt}
              onChange={(e) => set({ prompt: e.target.value })}
            />
          </label>
        </section>
        <Action
          variant="ghost"
          type="button"
          className="learning-summary"
          onClick={() => setTab("learning")}
        >
          <BrainCircuit size={19} />
          <span>
            <strong>{summary}</strong>
            <small>
              {value.prompt.trim()
                ? "Clear the topic to use automatic selection."
                : watch && audience.hint
                  ? audience.hint
                  : showWatch && review
                    ? "Watch results lead when consistent. Your reviews still count."
                    : "Manage what guides clip selection."}
            </small>
          </span>
          <ArrowRight size={16} />
        </Action>
      </TabsContent>
      <TabsContent value="captions">
        {value.language !== "off" && (
          <section className="settings-block">
            <h3>Subtitles</h3>
            <div className="generate">
              <Select
                label="Captions"
                items={[
                  ["pop", "Animated words"],
                  ["pulse", "Pulse on speech"],
                  ["reveal", "Progressive reveal"],
                  ["word", "Highlight words"],
                  ["phrase", "Phrases"],
                  ["off", "Off"],
                ]}
                value={
                  !value.captions
                    ? "off"
                    : value.words
                      ? value.motion && value.motion !== "none"
                        ? value.motion
                        : "word"
                      : "phrase"
                }
                onChange={(v) =>
                  set({
                    motion: ["pop", "reveal", "pulse"].includes(v) ? v : "none",
                    words: ["word", "pop", "pulse", "reveal"].includes(v),
                    captions: v !== "off",
                  })
                }
              />
              {!corrected &&
                value.language !== "off" &&
                value.language !== "en" &&
                value.captions && (
                  <Select
                    label="Caption language"
                    value={value.captionLanguage}
                    items={[
                      ["source", "Original speech"],
                      ["en", "English translation"],
                      ["roman", "Roman Hindi · Hinglish"],
                    ]}
                    onChange={(captionLanguage) =>
                      set({
                        captionLanguage,
                        storyMode: captionLanguage !== "en" && value.storyMode,
                      })
                    }
                  />
                )}
              {value.language !== "off" && value.captions && (
                <Select
                  label="Caption style"
                  items={captionThemes}
                  value={value.theme}
                  onChange={(theme) => set({ theme })}
                />
              )}
            </div>
            {value.captions && (
              <CaptionSample
                theme={value.theme}
                motion={value.words ? value.motion : "none"}
              />
            )}
          </section>
        )}
        {value.captions && value.captionLanguage === "en" && (
          <p className="hint">
            English captions are translated locally. Audio stays in the original
            language. Review names and word timing.
          </p>
        )}
        {value.captions && value.captionLanguage === "roman" && (
          <p className="hint">
            Converts Hindi script to Latin letters on this Mac. Check spellings
            before export.
          </p>
        )}
      </TabsContent>
      <TabsContent value="edit">
        <section className="settings-block">
          <h3>Editing preferences</h3>
          {value.quality !== "fast" &&
            (value.editorial ||
              value.vision ||
              ["Sport", "Demonstration"].includes(value.genre)) && (
              <VoiceSelect
                value={value.creator || ""}
                onChange={(creator) => set({ creator })}
              />
            )}

          {value.language !== "off" && value.captionLanguage !== "en" && (
            <label className="switch">
              Join interrupted stories
              <Switch
                checked={value.storyMode}
                onCheckedChange={(storyMode) => set({ storyMode })}
              />
            </label>
          )}
          {value.storyMode &&
            value.language !== "off" &&
            value.captionLanguage !== "en" && (
              <p className="hint">
                Reconnect delayed replies and cut repeated lines or subscription
                requests. Restore any cut in Pacing.
              </p>
            )}
          {value.language !== "off" && (
            <label className="switch">
              Balance speech volume
              <Switch
                checked={value.master}
                onCheckedChange={(master) => set({ master })}
              />
            </label>
          )}
          <label className="switch">
            Skip kept moments from this recording
            <Switch
              checked={value.fresh}
              onCheckedChange={(fresh) => set({ fresh })}
            />
          </label>
          {value.language !== "off" && (
            <label className="switch">
              Trim long pauses and isolated fillers
              <Switch
                checked={value.tighten}
                onCheckedChange={(tighten) => set({ tighten })}
              />
            </label>
          )}
          {value.genre === "Music" && (
            <p className="hint">
              Find highlights using movement and scene changes. Music links
              import video only. Local uploads keep their audio.
            </p>
          )}
          {value.language !== "off" && value.genre !== "Sport" && (
            <label className="switch">
              Local editorial review{" "}
              {status?.editorial
                ? "· titles & social captions"
                : "· see Settings → Connectors"}
              <Switch
                disabled={value.quality === "fast" || !status?.editorial}
                checked={value.editorial}
                onCheckedChange={(editorial) => set({ editorial })}
              />
            </label>
          )}
          {["hi", "auto"].includes(value.language) && status?.hindi && (
            <label>
              Hindi & Hinglish names · separate with commas
              <Input
                maxLength={240}
                placeholder="e.g. Riya, कीक्सी=Kixy, रील=Reel"
                value={value.vocabulary}
                onChange={(e) => set({ vocabulary: e.target.value })}
              />
            </label>
          )}
          {["Auto", "Interview", "Podcast"].includes(value.genre) &&
            ["auto", "stage", "fill"].includes(value.framing) &&
            value.ratio === "9:16" && (
              <label className="switch">
                Follow the speaker{" "}
                <Switch
                  disabled={value.quality === "fast"}
                  checked={value.speaker && value.quality !== "fast"}
                  onCheckedChange={(speaker) => set({ speaker })}
                />
              </label>
            )}
          <label className="switch">
            Analyze scenes locally ·{" "}
            {hasVision
              ? value.quality === "studio" && status?.studioVision
                ? "Qwen3 VL"
                : "SmolVLM"
              : "model unavailable"}
            <Switch
              disabled={value.quality === "fast" || !hasVision}
              checked={!!value.vision}
              onCheckedChange={(vision) => set({ vision })}
            />
          </label>
        </section>
      </TabsContent>
      <TabsContent value="learning">
        <section className="settings-block clip-learning">
          <h3>What guides your clips?</h3>
          {audienceSelect}
          <p className="hint">
            {audience.hint ||
              "Only this account’s history is used. Nothing is posted."}
          </p>
          <label className="switch">
            <span>
              <strong>Your reviews</strong>
              <small>
                Keep one clip and reject another from the same run. After 12
                matching recordings, Studio tests a local model against the
                usual order.
              </small>
            </span>
            <Switch
              aria-label="Your reviews"
              checked={review}
              onCheckedChange={(personalize) => set({ personalize })}
            />
          </label>
          <label className="switch">
            <span>
              <strong>Watch data</strong>
              <small>
                After six comparable posts, Studio gives more weight to openings
                or layouts that hold attention. Your reviews guide selection
                while evidence builds.
              </small>
            </span>
            <Switch
              aria-label="Watch data"
              checked={watch}
              onCheckedChange={(on) =>
                set({ destination, feedbackTarget: on ? "auto" : "off" })
              }
            />
          </label>
          <p className="learning-note" aria-live="polite">
            {summary}.{" "}
            {value.prompt.trim()
              ? "Clear the topic in Setup to use automatic selection."
              : review && showWatch
                ? "Watch results and reviews only apply to this audience."
                : "You can change this for each run."}
          </p>
        </section>
      </TabsContent>
    </Tabs>
  );
}

export function ClipSettings({
  initial,
  progress,
  source,
  close,
  confirm,
  silent = false,
}: {
  initial: Options;
  progress?: string;
  source?: string;
  close: () => void;
  confirm: (options: Options) => Promise<void> | void;
  silent?: boolean;
}) {
  const defaults = useOptions();
  const status = useStatus().data;
  const [custom, change] = useState<Options | null>(null);
  const choice = custom || initial;
  const value = {
    ...choice,
    editorial: !!status?.editorial && choice.editorial,
    vision: visionAvailable(status, choice.quality) && choice.vision,
  };
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  async function submit() {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await confirm(silent ? musicOptions(value) : value);
      close();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal
      title="Clip settings"
      busy={busy}
      close={() => {
        if (!busy) close();
      }}
    >
      {status?.niche && <span className="clip-badge">{status.niche.name}</span>}
      {source && (
        <span className="clip-source" title={source}>
          {source}
        </span>
      )}
      {silent && (
        <p>
          Video only. Clips will use visual moments without audio or subtitles.
        </p>
      )}
      <div inert={busy} className="clip-options">
        <OptionsForm
          value={silent ? musicOptions(value) : value}
          change={change}
          silent={silent}
        />
      </div>
      <div className="row spread">
        {error && (
          <div style={{ width: "100%" }}>
            <Problem message={error} />
          </div>
        )}
        <Button disabled={busy} onClick={() => change(defaults)}>
          Reset
        </Button>
        <div className="row">
          <Button disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button $primary disabled={busy} onClick={submit}>
            {busy ? (
              <Pending>{progress || "Starting…"}</Pending>
            ) : source ? (
              "Generate clips"
            ) : (
              "Done"
            )}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export async function getClips(video: Pick<Video, "url">, options: Options) {
  let url: URL;
  try {
    url = new URL(video.url);
  } catch {
    throw new Error("Paste a YouTube link or a public HTTPS video URL.");
  }
  if (url.protocol !== "https:" || url.username || url.password || url.port)
    throw new Error("Paste a public HTTPS video URL.");
  const key = crypto.randomUUID();
  const known =
    ["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"].includes(
      url.hostname,
    ) ||
    (url.hostname === "archive.org" && url.pathname.startsWith("/details/"));
  if (!known) {
    const job = await send<{ project: string }>(
      "/projects/from-link?key=" + key,
      { url: url.href, options },
    );
    return { id: job.project };
  }
  const item = await send<Source>("/explore/save", video);
  const p = await send<Project>("/projects", {
    source: item.id,
    title: item.info.title.slice(0, 180),
    credit: item.info.creator + " · " + item.url,
  });
  await send(
    "/projects/" + p.id + "/clip?key=" + key,
    item.info.music ? musicOptions(options) : options,
  );
  return p;
}

export function Import({
  studio = false,
  pid,
  locked = false,
  onBusy,
}: {
  studio?: boolean;
  pid?: string;
  locked?: boolean;
  onBusy?: (v: boolean) => void;
}) {
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [drag, setDrag] = useState(false),
    [error, fail] = useState(""),
    [progress, setProgress] = useState("");
  const [custom, setCustom] = useState<Options | null>(null),
    [open, setOpen] = useState<"settings" | "link" | File | null>(null);
  const defaults = useOptions(),
    route = useLocation();
  const options: Options = { ...defaults, ...route.state?.options, ...custom };

  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const file = useRef<HTMLInputElement>(null);
  const busy = !!progress || locked;
  async function start(options: Options, recording?: File) {
    if (busy) return;
    const request = new AbortController();
    controller.current = request;
    fail("");
    onBusy?.(true);
    try {
      const link = url.trim();
      if (recording) {
        if (
          !recording.size ||
          !/\.(mp4|webm|mov|avi|mkv|m4v|ogv)$/i.test(recording.name)
        )
          throw new Error(
            "Choose a nonempty MP4, MOV, MKV, AVI, M4V, OGV or WebM file.",
          );
        const form = new FormData();
        form.append("file", recording);
        form.append("options", JSON.stringify(options));
        setProgress("Importing…");
        const result = await send<{ project: string }>(
          "/projects/" + (pid ? pid + "/" : "") + "upload",
          form,
          "post",
          (n) =>
            setProgress(
              n === 100 ? "Preparing clips…" : "Importing " + n + "%",
            ),
        );
        if (!request.signal.aborted) navigate("/projects/" + result.project);
      } else {
        if (!link) return;
        setProgress("Checking link…");
        const p = await getClips({ url: link }, options);
        if (!request.signal.aborted)
          navigate("/projects/" + p.id, { state: { options } });
      }
    } finally {
      setProgress("");
      onBusy?.(false);
      if (file.current) file.current.value = "";
    }
  }
  return (
    <div
      className={"create-box " + (drag ? "drag" : "")}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        if (!busy && e.dataTransfer.files[0]) setOpen(e.dataTransfer.files[0]);
      }}
    >
      <Input
        hidden
        ref={file}
        type="file"
        aria-label="Select recording"
        accept="video/*,.mkv,.ogv"
        onChange={(e) => {
          if (e.target.files?.[0]) setOpen(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <div className="source-entry">
        {!pid && (
          <form
            className="url"
            onSubmit={(e) => {
              e.preventDefault();
              if (
                !URL.canParse(url.trim()) ||
                !url.trim().startsWith("https://")
              ) {
                fail("Paste a YouTube link or a public HTTPS video URL.");
                return;
              }
              setOpen("link");
            }}
          >
            <Link2 />
            <Input
              aria-invalid={!!error}
              aria-describedby={error ? "source-error" : undefined}
              aria-label="Source link"
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                fail("");
              }}
              placeholder="Paste a YouTube, Twitch, Kick or video link"
              disabled={busy}
            />
            <Button $primary disabled={!url.trim() || busy}>
              <Scissors size={16} />
              Get clips
            </Button>
          </form>
        )}
        {studio && <span className="choice">or</span>}
        <Button
          type="button"
          $primary={!!pid}
          disabled={busy}
          onClick={() => file.current?.click()}
        >
          <Upload size={16} />
          {drag ? "Drop to configure" : "Upload video"}
        </Button>
      </div>
      {studio && (
        <>
          <p className="hint">
            You can also drop a video here. Only use footage you have permission
            to download and edit.
          </p>
          <Separator />
        </>
      )}
      <div className="row create-actions">
        {studio && (
          <OutputOptions
            value={options}
            set={(patch) => setCustom({ ...options, ...patch })}
          />
        )}
        <Button disabled={busy} onClick={() => setOpen("settings")}>
          <SlidersHorizontal size={16} />
          Clip settings
        </Button>
      </div>
      {!studio && (
        <>
          <p className="settings-summary">
            {options.ratio} · Up to {options.limit} clips · ~{options.length}s ·{" "}
            {options.language === "off" || !options.captions
              ? "No captions"
              : options.words
                ? "Word highlights"
                : "Phrase captions"}
          </p>
          <p className="hint">
            {pid
              ? "Choose the original recording to review clip settings."
              : "Videos are downloaded and clipped on this Mac. Only use videos you have permission to download and edit."}
          </p>
        </>
      )}
      {!open && progress && (
        <div className="row progress-note" role="status">
          <Pending>{progress}</Pending>
        </div>
      )}
      {error && (
        <div id="source-error">
          <Problem message={error} />
        </div>
      )}
      {open && (
        <ClipSettings
          progress={progress}
          initial={options}
          source={
            open instanceof File
              ? open.name
              : open === "link"
                ? url.trim()
                : undefined
          }
          close={() => setOpen(null)}
          confirm={async (next) => {
            setCustom(next);
            if (open !== "settings")
              await start(next, open instanceof File ? open : undefined);
          }}
        />
      )}
    </div>
  );
}

export function DeleteProject({ p, close }: { p: Project; close: () => void }) {
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  const navigate = useNavigate();
  return (
    <Modal
      title="Delete project?"
      close={() => {
        if (!busy) close();
      }}
    >
      <p>
        Move “{p.title}” and its clips to Trash? Your original recording and
        exports stay on this Mac. You can restore the project in My projects.
      </p>
      {error && <Problem message={error} />}
      <div className="row spread">
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button
          className="danger"
          disabled={busy}
          onClick={async () => {
            wait(true);
            try {
              await send("/projects/" + p.id, undefined, "delete");
              close();
              navigate("/projects");
              notify("Project moved to Trash");
            } catch (e) {
              fail((e as Error).message);
            } finally {
              wait(false);
            }
          }}
        >
          <Trash2 size={15} />
          Delete project
        </Button>
      </div>
    </Modal>
  );
}
export function Restore({ p }: { p: Project }) {
  return (
    <Button
      onClick={async () => {
        try {
          await send("/projects/" + p.id + "/restore");
          notify("Project restored");
        } catch (e) {
          notify((e as Error).message);
        }
      }}
    >
      <Undo2 size={16} />
      Restore
    </Button>
  );
}
