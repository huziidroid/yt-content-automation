import { SoundPanel, Voiceover } from "./audio";
import { Switch } from "@studio/ui/shadcn/switch";
import { Range } from "@studio/ui";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Textarea } from "@studio/ui/shadcn/textarea";
import { Disclosure } from "@studio/ui";
import { captionThemes } from "./source";
import { Select } from "@studio/ui/select";
import { readSrt } from "@studio/utils/subtitles";
import { useMemo, useState, useRef, useEffect } from "react";
import { Link, useParams, useNavigate, useSearchParams } from "react-router";
import {
  Keyboard,
  Pause,
  Play,
  Undo2,
  Redo2,
  Download,
  ChevronLeft,
  ChevronRight,
  Plus,
  Save,
} from "lucide-react";
import { act, send, notify, useData } from "@studio/core";
import { Button, Empty, Loading, Modal, Pending, Problem } from "@studio/ui";
import { clock, media, activeNiche } from "@studio/utils";
import type { Cue, Edit, Detail, Media, Revision, Job } from "@studio/types";
import type { Preset } from "./system";

function WordCaption({
  theme,
  motion,
  cue,
  time,
  color,
}: {
  motion: Edit["motion"];
  theme: Edit["theme"];
  cue: Cue;
  time: number;
  color: string;
}) {
  const words = cue.text.trim().split(/\s+/);
  const times = cue.words || [];
  const measured =
    times.length === words.length &&
    times.every(
      (t, k) => t >= cue.start && t < cue.end && (!k || t > times[k - 1]),
    );
  if (measured && time < times[0]) return null;
  const i = measured
    ? Math.max(0, times.filter((t) => t <= time).length - 1)
    : Math.floor(((time - cue.start) * words.length) / (cue.end - cue.start));
  const size = theme === "spotlight" ? 1 : theme === "newsroom" ? 3 : 5;
  const group = Math.floor(i / size) * size;
  return (
    <>
      {words
        .slice(group, motion === "reveal" ? i + 1 : group + size)
        .map((w, j) => (
          <span
            key={cue.start + "-" + (group + j)}
            className={
              i === group + j && motion !== "none"
                ? "spoken-word " + motion
                : undefined
            }
            style={{
              display: "inline-block",
              ...(theme === "spotlight" && motion !== "none"
                ? {
                    textTransform: "uppercase",
                    fontSize:
                      "min(1em," + 104.7 / Math.max(1, w.length) + "cqw)",
                  }
                : {}),
              whiteSpace: "pre",
              color:
                i === group + j
                  ? color === "yellow"
                    ? "#50F2DB"
                    : "#FFDB4D"
                  : undefined,
            }}
          >
            {w}{" "}
          </span>
        ))}
    </>
  );
}
function cameraCenter(edit: Edit, time: number) {
  let x = edit.x;
  for (const point of edit.focus || []) {
    if (point.time > time) break;
    if (point.glide && point.time > edit.start && time - point.time < 0.38)
      return x + ((point.x - x) * (time - point.time)) / 0.38;
    x = point.x;
  }
  return x;
}

export function Editor() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const project = useData<Detail>("/projects/" + id);
  if (project.error) return <Empty>Could not load this project.</Empty>;
  if (!project.data) return <Loading />;
  return <LoadEdit key={id + params.toString()} data={project.data} />;
}

function LoadEdit({ data }: { data: Detail }) {
  const id = data.id;
  const [params] = useSearchParams();
  const did = params.get("draft");
  const draft = data.drafts.find((d) => d.id === did);
  // Pin history for this editing session. Background refreshes must not discard unsaved work.
  const [rid] = useState(() => params.get("revision") || draft?.info.revision);
  const revision = useData<Revision>(rid ? "/revisions/" + rid : "");
  const transcript = useData<Cue[]>(
    rid
      ? ""
      : "/projects/" + id + "/transcript" + (draft ? "?job=" + draft.job : ""),
  );
  const m = data.media;
  if (data && !m)
    return (
      <Empty>
        <Link className="textlink" to={"/projects/" + id}>
          Attach or restore footage in the project →
        </Link>
      </Empty>
    );
  if (revision.error || transcript.error)
    return <Empty>Could not load this edit.</Empty>;
  if (!m || (rid && !revision.data) || (!rid && !transcript.data))
    return <Loading />;
  if (did && !draft) return <Empty>Unknown clip</Empty>;
  const cut = params.has("cut")
    ? data.cuts?.[Number(params.get("cut"))]
    : undefined;
  if (params.has("cut") && (!cut || cut.end > m.duration))
    return (
      <Empty>
        This cut is outside the recording. Adjust its trim in Review.
      </Empty>
    );
  const info = draft?.info;
  const requested = params.get("opening");
  const chosen = info?.story?.alternatives?.find(
    (option) =>
      String(option.start) === requested &&
      option.start >= info.start &&
      option.start < info.end - 0.1 &&
      !info.cuts?.some((c) => c.start <= option.start && c.end > option.start),
  );

  const sound = {
    bed: "",
    bedVolume: 20,
    duck: true,
    denoise: false,
    voice: "",
    sweep: false,
  };
  const initial: Edit = revision.data?.edit
    ? ({
        ...sound,
        ...revision.data.edit,
        theme: revision.data.edit.theme ?? "classic",
        cuts: revision.data.edit.cuts ?? [],
        headline: revision.data.edit.headline ?? "",
        motion: revision.data.edit.motion ?? "none",
      } as Edit)
    : {
        ...sound,
        start: chosen?.start ?? info?.start ?? cut?.start ?? 0,
        end: info?.end ?? cut?.end ?? m.duration,
        ratio: info?.ratio ?? "9:16",
        layout: info?.layout ?? "fit",
        x: info?.x ?? 50,
        focus: info?.focus ?? [],
        theme: info?.theme ?? "classic",
        cuts: info?.cuts ?? [],
        volume: 100,
        headline:
          chosen && chosen.start !== info?.start ? "" : (info?.headline ?? ""),
        motion: info?.motion ?? "none",
        captions: info?.captions ?? "off",
        color: "white",
        size: info?.size ?? 18,
        position: info?.position ?? "bottom",
        master: info?.master ?? false,
        pushIn: info?.pushIn ?? false,
        cues: transcript.data || [],
      };
  return (
    <Workspace
      key={
        rid ||
        (did && did + ":" + (chosen?.start ?? "")) ||
        params.get("cut") ||
        id
      }
      project={data}
      recording={m}
      draft={did || revision.data?.draft || null}
      initial={initial}
    />
  );
}

function Workspace({
  project,
  recording: m,
  draft,
  initial,
}: {
  project: Detail;
  recording: Media;
  draft: string | null;
  initial: Edit;
}) {
  const [timeline, setEdit] = useState(initial);
  // Keep pacing choices outside the current trim for undo and opening comparisons.
  const edit = useMemo(
    () => ({
      ...timeline,
      cuts: timeline.cuts.filter(
        (c) => c.start >= timeline.start && c.end <= timeline.end,
      ),
    }),
    [timeline],
  );
  const [behind, undo] = useState<Edit[]>([]),
    [ahead, redo] = useState<Edit[]>([]);
  const subtitleInput = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const stack = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const v = video.current,
      canvas = stack.current;
    if (
      !v ||
      !canvas ||
      ![
        "stack",
        "blur",
        "stage",
        "detail",
        "reaction",
        "slides",
        "night",
        "action",
      ].includes(edit.layout)
    )
      return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const half = canvas.height / 2;
    let frameId = 0;
    const draw = () => {
      if (v.readyState < 2) return;
      if (edit.layout === "slides") {
        const w = canvas.width,
          h = canvas.height,
          top = Math.round(h * 0.2) * 2;
        const col = v.videoWidth / 4,
          half = v.videoHeight / 2;
        ctx.fillStyle = "black";
        ctx.fillRect(0, 0, w, h);
        const scale = Math.max(w / 2 / col, top / half);
        const sw = w / 2 / scale,
          sh = top / scale;
        for (const i of [0, 1]) {
          ctx.drawImage(
            v,
            (edit.x < 50 ? 0 : 3 * col) + (col - sw) / 2,
            i * half + (half - sh) / 2,
            sw,
            sh,
            (i * w) / 2,
            0,
            w / 2,
            top,
          );
        }
        const fit = Math.min(w / (3 * col), (h - top) / v.videoHeight);
        ctx.drawImage(
          v,
          edit.x < 50 ? col : 0,
          0,
          3 * col,
          v.videoHeight,
          (w - 3 * col * fit) / 2,
          h - v.videoHeight * fit,
          3 * col * fit,
          v.videoHeight * fit,
        );
        return;
      }
      if (edit.layout === "reaction") {
        const w = canvas.width,
          h = canvas.height,
          top = h * 0.6;
        const cover = (
          x: number,
          y: number,
          width: number,
          height: number,
          dy: number,
          dh: number,
        ) => {
          const scale = Math.max(w / width, dh / height);
          ctx.drawImage(
            v,
            x + (width - w / scale) / 2,
            y + (height - dh / scale) / 2,
            w / scale,
            dh / scale,
            0,
            dy,
            w,
            dh,
          );
        };
        const gameWidth = Math.min(v.videoWidth, (w * v.videoHeight) / top);
        const gameLeft = Math.min(
          v.videoWidth - gameWidth,
          v.videoWidth * 0.38,
        );
        cover(
          edit.x < 50 ? gameLeft : v.videoWidth - gameWidth - gameLeft,
          0,
          gameWidth,
          v.videoHeight,
          0,
          top,
        );
        cover(
          edit.x < 50 ? 0 : v.videoWidth * 0.56,
          v.videoHeight * 0.44,
          v.videoWidth * 0.44,
          v.videoHeight * 0.56,
          top,
          h - top,
        );
        return;
      }
      if (edit.layout === "stage" || edit.layout === "detail") {
        const width = canvas.width,
          height = canvas.height;
        const lower = Math.round(height / 6) * 2,
          upper =
            edit.layout === "detail"
              ? Math.round(height * 0.21) * 2
              : height - lower;
        const x = cameraCenter(edit, v.currentTime);
        const scale = Math.max(
          ((edit.layout === "detail" ? 2 : 1) * width) / v.videoWidth,
          upper / v.videoHeight,
        );
        const w = width / scale,
          h = upper / scale;
        const left = Math.max(
          0,
          Math.min(v.videoWidth - w, (x * v.videoWidth) / 100 - w / 2),
        );
        ctx.fillStyle = edit.layout === "detail" ? "#10121c" : "black";
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(
          v,
          left,
          (v.videoHeight - h) / 2,
          w,
          h,
          0,
          0,
          width,
          upper,
        );
        const fit = Math.min(width / v.videoWidth, lower / v.videoHeight);
        const fw = v.videoWidth * fit,
          fh = v.videoHeight * fit;
        ctx.drawImage(
          v,
          (width - fw) / 2,
          height - lower + (lower - fh) / 2,
          fw,
          fh,
        );
        return;
      }
      if (edit.layout === "night" || edit.layout === "action") {
        const w = canvas.width,
          h = canvas.height,
          fill = Math.max(w / v.videoWidth, h / v.videoHeight);
        const active = Math.min(
          h,
          Math.round(w * (edit.layout === "night" ? 0.61 : 0.48)) * 2,
        );
        const zoom = Math.max(w / v.videoWidth, active / v.videoHeight);
        const sw = w / zoom,
          sh = active / zoom;
        ctx.filter = "blur(12px) brightness(65%)";
        ctx.drawImage(
          v,
          (w - v.videoWidth * fill) / 2,
          (h - v.videoHeight * fill) / 2,
          v.videoWidth * fill,
          v.videoHeight * fill,
        );
        ctx.filter = edit.layout === "night" ? "url(#game-exposure)" : "none";
        ctx.drawImage(
          v,
          Math.max(
            0,
            Math.min(
              v.videoWidth - sw,
              (cameraCenter(edit, v.currentTime) * v.videoWidth) / 100 - sw / 2,
            ),
          ),
          (v.videoHeight - sh) / 2,
          sw,
          sh,
          0,
          (h - active) / 2,
          w,
          active,
        );
        ctx.filter = "none";
        return;
      }
      if (edit.layout === "blur") {
        const width = canvas.width,
          height = canvas.height;
        const fit = Math.min(width / v.videoWidth, height / v.videoHeight);
        const fill = Math.max(width / v.videoWidth, height / v.videoHeight);
        for (const size of [fill, fit]) {
          ctx.filter = size === fit ? "none" : "blur(12px) brightness(70%)";
          const w = v.videoWidth * size,
            h = v.videoHeight * size;
          ctx.drawImage(v, (width - w) / 2, (height - h) / 2, w, h);
        }
        return;
      }
      const scale = Math.max(canvas.width / v.videoWidth, half / v.videoHeight);
      const w = canvas.width / scale,
        h = half / scale,
        top = (v.videoHeight - h) / 2;
      ctx.drawImage(v, 0, top, w, h, 0, 0, canvas.width, half);
      ctx.drawImage(
        v,
        v.videoWidth - w,
        top,
        w,
        h,
        0,
        half,
        canvas.width,
        half,
      );
    };
    if (typeof v.requestVideoFrameCallback !== "function") {
      draw();
      v.addEventListener("timeupdate", draw);
      return () => v.removeEventListener("timeupdate", draw);
    }
    const next = () => {
      draw();
      frameId = v.requestVideoFrameCallback(next);
    };
    next();
    v.addEventListener("seeked", draw);
    return () => {
      v.cancelVideoFrameCallback(frameId);
      v.removeEventListener("seeked", draw);
    };
  }, [edit.layout, edit.ratio, edit.x, edit.focus, edit.start]);
  const [playing, play] = useState(false),
    [time, tick] = useState(initial.start);
  const [audioBusy, setAudioBusy] = useState("");
  const [modal, show] = useState(""),
    [name, rename] = useState(""),
    [saving, setSaving] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const presets = useData<Preset[]>("/templates").data || [];
  const navigate = useNavigate();
  const shortened = edit.cuts.reduce(
    (total, cut) => total + cut.end - cut.start,
    0,
  );
  const duration = edit.end - edit.start - shortened;
  const sourceDraft = project.drafts.find((d) => d.id === draft)?.info;
  const suggested = sourceDraft?.cuts ?? initial.cuts;
  const openings =
    sourceDraft?.story?.alternatives?.filter((a) => a.start <= edit.end - 1) ??
    [];
  const available = suggested.filter(
    (c) => c.start >= edit.start && c.end <= edit.end,
  );
  useEffect(() => {
    if (location.hash === "#opening")
      document.getElementById("opening")?.focus();
  }, [draft]);
  const frame = 1 / (m.fps || 30);
  const ratio =
    edit.ratio === "9:16" ? 9 / 16 : edit.ratio === "1:1" ? 1 : 4 / 5;
  const fraction = (ratio * m.height) / m.width;
  const focus = cameraCenter(edit, time);
  const x =
    fraction >= 1
      ? 50
      : 100 *
        Math.min(1, Math.max(0, (focus / 100 - fraction / 2) / (1 - fraction)));
  const activeCue = edit.cues.findIndex((c) => time >= c.start && time < c.end);
  const cutKey =
    "reel-" +
    activeNiche +
    "-" +
    project.id +
    "-" +
    (new URLSearchParams(location.search).get("revision") ||
      draft ||
      new URLSearchParams(location.search).get("cut") ||
      "manual");
  const [restorable, restore] = useState(() => !!localStorage.getItem(cutKey));
  const dirty = useRef(false);
  function change(patch: Partial<Edit>) {
    dirty.current = true;
    undo((prev) => [...prev.slice(-49), timeline]);
    redo([]);
    setEdit({ ...timeline, ...patch });
  }
  function move(back: boolean) {
    const a = back ? behind : ahead;
    if (!a.length) return;
    dirty.current = true;
    (back ? undo : redo)(a.slice(0, -1));
    (back ? redo : undo)((prev) => [...prev, timeline]);
    setEdit(a[a.length - 1]);
  }
  const current = useRef(timeline);
  const [error, fail] = useState("");
  useEffect(() => {
    function persist() {
      if (!dirty.current) return;
      try {
        localStorage.setItem(cutKey, JSON.stringify(current.current));
        dirty.current = false;
      } catch {
        notify("Autosave unavailable. Save a revision to keep your changes.");
      }
    }
    window.addEventListener("pagehide", persist);
    return () => {
      window.removeEventListener("pagehide", persist);
      persist();
    };
  }, [cutKey]);
  useEffect(() => {
    current.current = timeline;
    if (!dirty.current) return;
    const id = setTimeout(() => {
      try {
        if (!dirty.current) return;
        localStorage.setItem(cutKey, JSON.stringify(timeline));
        dirty.current = false;
      } catch {
        notify("Save a revision. Local autosave storage is full.");
      }
    }, 400);
    return () => clearTimeout(id);
  }, [timeline, cutKey]);
  useEffect(() => {
    if (video.current) video.current.volume = edit.volume / 100;
  }, [edit.volume]);
  function seek(t: number) {
    const value = Math.max(0, Math.min(m.duration, t));
    if (video.current) video.current.currentTime = value;
    tick(value);
  }
  function trim(side: "start" | "end", t: number) {
    const value =
      side === "start"
        ? Math.min(edit.end - 0.1, Math.max(0, t))
        : Math.max(edit.start + 0.1, Math.min(m.duration, t));
    change({ [side]: value });
    seek(value);
  }
  function updateCue(i: number, patch: Partial<Cue>) {
    const cues = [...edit.cues];
    const old = cues[i];
    const next = { ...old, ...patch };
    const sameTiming =
      next.start === old.start &&
      next.end === old.end &&
      next.text.trim().split(/\s+/).length ===
        old.text.trim().split(/\s+/).length;
    cues[i] = { ...next, words: sameTiming ? old.words : [] };
    change({ cues });
  }
  function toggle() {
    const v = video.current;
    if (!v) return;
    if (!v.paused) {
      v.pause();
      return;
    }
    if (time < edit.start || time >= edit.end - 0.05) seek(edit.start);
    void v
      .play()
      .catch(() =>
        setPlaybackError(
          "Playback interrupted. Check the recording and retry.",
        ),
      );
  }
  useEffect(() => {
    if (!playing) return;
    let id = 0,
      last = 0;
    function step() {
      const v = video.current;
      if (!v) return;
      const skip = edit.cuts.find(
        (c) => v.currentTime >= c.start && v.currentTime < c.end,
      );
      if (skip && !v.seeking) v.currentTime = skip.end;
      if (v.currentTime >= edit.end) {
        v.pause();
        seek(edit.end);
        return;
      }
      if (performance.now() - last > (edit.captions === "word" ? 30 : 90)) {
        tick(v.currentTime);
        last = performance.now();
      }
      id = requestAnimationFrame(step);
    }
    step();
    return () => cancelAnimationFrame(id);
  }, [playing, edit.end, edit.cuts, edit.captions]);
  useEffect(() => {
    const v = video.current;
    if (!v || !edit.pushIn || edit.layout !== "fill") return;
    let id = 0;
    function updateZoom() {
      if (!v) return;
      const now = v.currentTime;
      const skipped = edit.cuts.reduce(
        (sum, c) => sum + Math.max(0, Math.min(now, c.end) - c.start),
        0,
      );
      const progress = Math.max(
        0,
        Math.min(1, (now - edit.start - skipped) / 3),
      );
      v.style.transform = `scale(${1.03 - 0.03 * Math.cos(Math.PI * progress)})`;
      if (playing && progress < 1) id = requestAnimationFrame(updateZoom);
    }
    function draw() {
      cancelAnimationFrame(id);
      updateZoom();
    }
    draw();
    v.addEventListener("seeked", draw);
    return () => {
      cancelAnimationFrame(id);
      v.removeEventListener("seeked", draw);
      v.style.transform = "";
    };
  }, [edit.pushIn, edit.layout, edit.cuts, edit.start, playing]);
  const [help, setHelp] = useState(false);
  const [playbackError, setPlaybackError] = useState("");
  const [loading, buffer] = useState(true);
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      const target = e.target as HTMLElement;
      if (
        modal ||
        help ||
        e.altKey ||
        e.defaultPrevented ||
        target.closest(
          "audio, video, input, textarea, select, [role=dialog], [role=slider], [role=combobox], [role=listbox], [role=menu], [contenteditable=true]",
        )
      )
        return;
      const key = e.key.toLowerCase();
      if (e.metaKey || e.ctrlKey) {
        if (key === "z") move(!e.shiftKey);
        else if (key === "s") open("Save revision");
        else return;
      } else if (target.closest("button,a")) return;
      else if (key === "?") setHelp(true);
      else if (key === "i") trim("start", time);
      else if (key === "o") trim("end", time);
      else if (key === " ") toggle();
      else if (key === "arrowleft" || key === "arrowright") {
        video.current?.pause();
        seek(time + (key === "arrowleft" ? -frame : frame));
      } else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  });
  function save() {
    setSaving(true);
    act(async () => {
      try {
        if (edit.cues.some((c) => c.start >= c.end || !c.text.trim()))
          throw new Error("Check empty captions and cue times.");
        if (modal === "Template") {
          const { start, end, cues, focus, headline, cuts, ...style } = edit;
          await send("/templates?name=" + encodeURIComponent(name), style);
          notify("Template saved");
        } else {
          const rev = await send<Revision>(
            "/projects/" + project.id + "/revisions",
            { name, edit, draft },
          );
          if (current.current === timeline) {
            dirty.current = false;
            restore(false);
            localStorage.removeItem(cutKey);
          }
          if (modal === "Export") {
            await send<Job>("/revisions/" + rev.id + "/export");
            notify("Export queued");
            navigate("/settings/queue");
          } else
            notify(
              draft
                ? "Clip saved. Updating the project preview…"
                : "Revision saved in project history",
            );
        }
        show("");
      } catch (e) {
        fail(e instanceof Error ? e.message : "Could not save");
      } finally {
        setSaving(false);
      }
    });
  }
  function open(label: string) {
    if (audioBusy) return;
    rename(
      label === "Template"
        ? "My template"
        : sourceDraft?.socialCaption
          ? sourceDraft.title
          : project.title.slice(0, 60) + " · " + clock(edit.start),
    );
    fail("");
    show(label);
  }
  const transcriptLines = useMemo(
    () => (
      <div className="lines">
        {edit.cues.map((c, i) => {
          const removed = edit.cuts.some(
            (cut) => c.start >= cut.start && c.end <= cut.end,
          );
          return (
            <Action
              variant="ghost"
              key={i}
              aria-current={activeCue === i ? "time" : undefined}
              className={
                (i === activeCue || i === selected ? "line on" : "line") +
                (removed || c.end <= edit.start || c.start >= edit.end
                  ? " muted"
                  : "")
              }
              onClick={() => {
                setSelected(i);
                seek(c.start);
              }}
            >
              <time>{clock(c.start)}</time>
              <span dir="auto">
                {removed && <b>Cut · </b>}
                {c.text}
              </span>
            </Action>
          );
        })}
        {!edit.cues.length && (
          <p>
            No transcript. Generate clips with speech enabled or add a caption.
          </p>
        )}
      </div>
    ),
    [edit.cues, edit.cuts, edit.start, edit.end, activeCue, selected],
  );
  useEffect(() => {
    const line = document.querySelector<HTMLElement>(
      ".lines [aria-current=time]",
    );
    if (line && line.parentElement)
      line.parentElement.scrollTop = Math.max(
        0,
        line.offsetTop - line.parentElement.offsetTop - 60,
      );
  }, [playing ? activeCue : -1]);
  // One path for all caption intervals, independent of playback ticks.
  const captionPath = useMemo(
    () =>
      edit.cues
        .map(
          (c) =>
            "M" +
            (1000 * c.start) / m.duration +
            " 5h" +
            (1000 * (c.end - c.start)) / m.duration +
            "v20H" +
            (1000 * c.start) / m.duration +
            "Z",
        )
        .join(" "),
    [edit.cues, m.duration],
  );
  const cue = selected !== null ? edit.cues[selected] : null;
  return (
    <>
      <div className="row spread toolbar">
        <Link to={"/projects/" + project.id} className="row">
          <ChevronLeft />
          {project.title}
        </Link>
        <div className="row actions">
          <Action
            variant="ghost"
            aria-label="Undo"
            title="Undo (⌘Z)"
            disabled={!behind.length}
            onClick={() => move(true)}
          >
            <Undo2 />
          </Action>
          <Action
            variant="ghost"
            aria-label="Redo"
            title="Redo (⇧⌘Z)"
            disabled={!ahead.length}
            onClick={() => move(false)}
          >
            <Redo2 />
          </Action>
          <Action
            variant="ghost"
            title="Keyboard shortcuts (?)"
            aria-label="Keyboard shortcuts"
            onClick={() => setHelp(true)}
          >
            <Keyboard />
          </Action>
          <Button
            disabled={!!audioBusy}
            title="Save revision (⌘S)"
            onClick={() => open("Save revision")}
          >
            <Save size={15} />
            Save
          </Button>
          <Button
            disabled={!!audioBusy}
            $primary
            onClick={() => open("Export")}
          >
            <Download size={15} />
            Export
          </Button>
        </div>
      </div>
      {help && (
        <Modal title="Keyboard shortcuts" close={() => setHelp(false)}>
          {[
            ["Play or pause", "Space"],
            ["Step one frame", "←  →"],
            ["Set in and out points", "I  O"],
            ["Undo or redo", "⌘Z  ⇧⌘Z"],
            ["Save revision", "⌘S"],
            ["Keyboard shortcuts", "?"],
          ].map(([action, keys]) => (
            <p className="row spread" key={action}>
              {action}
              <kbd>{keys}</kbd>
            </p>
          ))}
        </Modal>
      )}
      {playbackError && (
        <Problem
          message={playbackError}
          retry={() => {
            setPlaybackError("");
            video.current?.load();
          }}
        />
      )}
      {restorable && (
        <div className="panel row">
          An autosaved edit is available.{" "}
          <Button
            onClick={() => {
              change(JSON.parse(localStorage.getItem(cutKey)!));
              restore(false);
            }}
          >
            Restore edit
          </Button>
          <Action
            variant="ghost"
            onClick={() => {
              restore(false);
              localStorage.removeItem(cutKey);
            }}
          >
            Dismiss
          </Action>
        </div>
      )}
      <div
        className="editor"
        onPlayCapture={(event) => {
          event.currentTarget
            .querySelectorAll<HTMLMediaElement>("audio,video")
            .forEach((player) => {
              if (player !== event.target) player.pause();
            });
        }}
      >
        <section className="transcript">
          <div className="row spread">
            <h3>Transcript</h3>
            <Action
              variant="ghost"
              title="Add caption"
              onClick={() => {
                if (activeCue >= 0 || time >= m.duration)
                  return notify(
                    "Place the playhead in a gap to add a caption.",
                  );
                const next = edit.cues.findIndex((c) => c.start > time);
                const index = next < 0 ? edit.cues.length : next;
                const cues = [...edit.cues];
                cues.splice(index, 0, {
                  start: time,
                  end: Math.min(time + 2, cues[index]?.start ?? m.duration),
                  text: "New caption",
                });
                change({ cues });
                setSelected(index);
              }}
            >
              <Plus />
            </Action>
          </div>
          <div className="row spread subtitleTools">
            <Action
              variant="ghost"
              className="textlink"
              onClick={() => subtitleInput.current?.click()}
            >
              Import SRT
            </Action>
            <small>Source timecodes</small>
            <Input
              ref={subtitleInput}
              type="file"
              accept=".srt"
              hidden
              aria-label="Import source subtitles"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (!file) return;
                act(async () => {
                  if (file.size > 4000000)
                    throw new Error("Choose an SRT smaller than 4 MB.");
                  const cues = readSrt(await file.text(), m.duration);
                  setSelected(null);
                  change({ cues, captions: "srt" });
                  notify(
                    "Subtitles imported. Undo to restore the previous transcript.",
                  );
                });
              }}
            />
          </div>
          {transcriptLines}
          {selected !== null && cue && (
            <div className="cueform">
              <Textarea
                aria-label="Caption text"
                value={cue.text}
                dir="auto"
                onChange={(e) => updateCue(selected, { text: e.target.value })}
              />
              {cue.original && cue.original !== cue.text && (
                <Disclosure
                  className="editor-note"
                  title={<>Original transcript</>}
                >
                  <p dir="auto">{cue.original}</p>
                  <Action
                    variant="ghost"
                    className="textlink"
                    onClick={() =>
                      updateCue(selected, { text: cue.original!, words: [] })
                    }
                  >
                    Restore wording
                  </Action>
                </Disclosure>
              )}
              <div className="row">
                <Input
                  aria-label="Cue start"
                  type="number"
                  step=".01"
                  min={0}
                  value={cue.start}
                  onChange={(e) =>
                    updateCue(selected, { start: +e.target.value })
                  }
                />
                <Input
                  aria-label="Cue end"
                  type="number"
                  step=".01"
                  value={cue.end}
                  onChange={(e) =>
                    updateCue(selected, { end: +e.target.value })
                  }
                />
              </div>
              <div className="row">
                <Action
                  variant="ghost"
                  onClick={() => trim("start", cue.start)}
                >
                  Set in <kbd>I</kbd>
                </Action>
                <Action variant="ghost" onClick={() => trim("end", cue.end)}>
                  Set out <kbd>O</kbd>
                </Action>
                <Action
                  variant="ghost"
                  onClick={() => {
                    change({
                      cues: edit.cues.filter((_, i) => i !== selected),
                    });
                    setSelected(null);
                  }}
                >
                  Remove
                </Action>
              </div>
            </div>
          )}
        </section>
        <svg
          aria-hidden="true"
          width="0"
          height="0"
          style={{ position: "absolute" }}
        >
          <defs>
            <filter id="game-exposure" colorInterpolationFilters="sRGB">
              <feComponentTransfer>
                <feFuncR
                  type="gamma"
                  amplitude="1"
                  exponent="0.58"
                  offset="0"
                />
                <feFuncG
                  type="gamma"
                  amplitude="1"
                  exponent="0.58"
                  offset="0"
                />
                <feFuncB
                  type="gamma"
                  amplitude="1"
                  exponent="0.58"
                  offset="0"
                />
              </feComponentTransfer>
            </filter>
          </defs>
        </svg>
        <div className="stage">
          <div className="screen" style={{ aspectRatio: ratio }}>
            <video
              ref={video}
              hidden={[
                "stack",
                "blur",
                "stage",
                "detail",
                "reaction",
                "slides",
                "night",
                "action",
              ].includes(edit.layout)}
              src={media(m.playback)}
              style={{
                objectFit: edit.layout === "fill" ? "cover" : "contain",
                objectPosition: x + "% center",
              }}
              onWaiting={() => buffer(true)}
              onCanPlay={() => buffer(false)}
              onError={() => {
                buffer(false);
                setPlaybackError(
                  "Could not play this recording. Check the original file.",
                );
              }}
              onLoadedMetadata={() => seek(edit.start)}
              onClick={toggle}
              onPlay={() => play(true)}
              onPause={() => play(false)}
            />
            {[
              "stack",
              "blur",
              "stage",
              "detail",
              "reaction",
              "slides",
              "night",
              "action",
            ].includes(edit.layout) && (
              <canvas
                ref={stack}
                width={540}
                height={Math.round(540 / ratio)}
                onClick={toggle}
                style={{ width: "100%", height: "100%", cursor: "pointer" }}
              />
            )}
            {loading && (
              <div className="buffer" role="status">
                <Pending>Loading preview…</Pending>
              </div>
            )}
            {!loading &&
              edit.headline &&
              time >= edit.start &&
              time < Math.min(edit.end, edit.start + 3) && (
                <div
                  style={
                    edit.layout === "detail" &&
                    edit.position === "middle" &&
                    edit.headline.length <= 20
                      ? { top: "58.6%" }
                      : undefined
                  }
                  className={
                    "caption headline " +
                    (edit.position === "middle" ||
                    (["action", "blur"].includes(edit.layout) &&
                      edit.position !== "top")
                      ? "top"
                      : "middle")
                  }
                >
                  {edit.headline}
                </div>
              )}
            {!loading &&
              ["word", "burn"].includes(edit.captions) &&
              activeCue >= 0 && (
                <div
                  dir="auto"
                  className={"caption " + edit.position}
                  style={{
                    bottom:
                      edit.ratio === "9:16" &&
                      edit.position === "lower" &&
                      edit.captions === "word" &&
                      edit.motion !== "none"
                        ? edit.layout === "action"
                          ? "11.5%"
                          : edit.layout === "blur"
                            ? "19%"
                            : undefined
                        : undefined,
                    fontFamily: {
                      classic: "Arial",
                      impact: "Arial Black",
                      editorial: "Georgia",
                      boxed: "Helvetica Neue",
                      spotlight: "Arial Black",
                      newsroom: "Helvetica Neue",
                    }[edit.theme],
                    backgroundColor: ["boxed", "newsroom"].includes(edit.theme)
                      ? "#131319"
                      : undefined,
                    color: edit.color,
                    fontSize: (edit.size / 288) * 100 + "cqh",
                  }}
                >
                  {edit.captions === "word" ? (
                    <WordCaption
                      theme={edit.theme}
                      motion={edit.motion}
                      cue={edit.cues[activeCue]}
                      time={time}
                      color={edit.color}
                    />
                  ) : (
                    edit.cues[activeCue].text
                  )}
                </div>
              )}
          </div>
          <div className="row transport">
            <Action
              variant="ghost"
              aria-label="Previous frame"
              title="Previous frame (←)"
              onClick={() => seek(time - frame)}
            >
              <ChevronLeft />
            </Action>
            <Action
              variant="ghost"
              title="Play or pause (Space)"
              aria-label={playing ? "Pause" : "Play"}
              onClick={toggle}
            >
              {playing ? <Pause /> : <Play />}
            </Action>
            <Action
              variant="ghost"
              aria-label="Next frame"
              title="Next frame (→)"
              onClick={() => seek(time + frame)}
            >
              <ChevronRight />
            </Action>
            <time>{clock(time, true)}</time>
          </div>
        </div>
        <section className="properties">
          <h3>Inspector</h3>
          {sourceDraft && openings.length > 0 && (
            <Select
              id="opening"
              label="Opening"
              value={String(edit.start)}
              items={[
                ...(edit.start !== sourceDraft.start &&
                !openings.some((o) => o.start === edit.start)
                  ? [[String(edit.start), "Custom trim"] as [string, string]]
                  : []),
                ...(sourceDraft.start < edit.end - 0.1
                  ? [
                      [
                        String(sourceDraft.start),
                        "Original · " + sourceDraft.story?.opening,
                      ] as [string, string],
                    ]
                  : []),
                ...openings.map(
                  (o) =>
                    [
                      String(o.start),
                      (o.start === sourceDraft.story?.recommendedStart
                        ? "Recommended · "
                        : "") +
                        clock(o.start) +
                        " · " +
                        o.text,
                    ] as [string, string],
                ),
              ]}
              onChange={(value) => trim("start", Number(value))}
            />
          )}
          {sourceDraft?.story?.comparison && (
            <p className="editor-guide">
              {
                sourceDraft.story.comparison.find((v) => v.start === edit.start)
                  ?.reason
              }{" "}
              {edit.start === sourceDraft.story.recommendedStart
                ? "· Recommended"
                : ""}
            </p>
          )}
          {presets.length > 0 && (
            <Select
              label="Apply template"
              value=""
              items={[
                ["", "Choose preset"],
                ...presets.map((p) => [p.id, p.name] as [string, string]),
              ]}
              onChange={(id) => {
                const p = presets.find((t) => t.id === id);
                if (
                  p &&
                  ["stack", "reaction", "slides"].includes(p.style.layout) &&
                  m.width / m.height < 1.55
                ) {
                  notify("Choose a single-frame template for this recording.");
                  return;
                }
                if (p)
                  change({
                    ...p.style,
                    pushIn: p.style.pushIn ?? false,
                    focus: [],
                  });
              }}
            />
          )}
          <Select
            label="Canvas"
            items={["9:16", "4:5", "1:1"]}
            value={edit.ratio}
            onChange={(v) =>
              change({
                ratio: v as Edit["ratio"],
                layout:
                  ["stack", "reaction", "slides"].includes(edit.layout) &&
                  v !== "9:16"
                    ? "fit"
                    : edit.layout,
              })
            }
          />
          <Select
            label="Framing"
            items={[
              ["fit", "Fit full frame"],
              ["blur", "Blurred background"],
              ["night", "Low-light gameplay"],
              ["action", "Wide close-up"],
              ["stage", "Close-up + wide shot"],
              ["detail", "Detail + full screen"],
              ["fill", "Fill and crop"],
              ...(edit.ratio === "9:16" && m.width / m.height >= 1.55
                ? [
                    ["stack", "Stack two speakers"] as [string, string],
                    ["reaction", "Gameplay + reaction"] as [string, string],
                    ["slides", "Two guests + screen share"] as [string, string],
                  ]
                : []),
            ]}
            value={edit.layout}
            onChange={(v) =>
              change({
                layout: v as Edit["layout"],
                ...(v === "detail"
                  ? { position: "middle" as const, size: 15 }
                  : {}),
              })
            }
          />
          {edit.layout === "fill" && (
            <label className="switch">
              Slow zoom in · first 3 seconds
              <Switch
                checked={!!edit.pushIn}
                onCheckedChange={(pushIn) => change({ pushIn })}
              />
            </label>
          )}
          {["reaction", "slides"].includes(edit.layout) && (
            <Select
              label={
                edit.layout === "slides" ? "Guest column" : "Reaction camera"
              }
              items={[
                ["0", edit.layout === "slides" ? "Left" : "Bottom left"],
                ["100", edit.layout === "slides" ? "Right" : "Bottom right"],
              ]}
              value={edit.x < 50 ? "0" : "100"}
              onChange={(v) => change({ x: Number(v) })}
            />
          )}
          {["fill", "stage", "detail"].includes(edit.layout) && (
            <label>
              {edit.focus?.length ? "Auto focus" : "Subject position"} · {focus}
              %
              <Range
                label="Subject position"
                value={focus}
                change={(v) => change({ x: v, focus: [] })}
              />
            </label>
          )}
          {(available.length > 0 || edit.cuts.length > 0) && (
            <Disclosure
              className="editor-note"
              title={<>Pacing · {shortened.toFixed(1)}s removed</>}
            >
              {edit.cuts.map((c) => (
                <div key={c.start} className="row">
                  <span>
                    {clock(c.start, true)} · {c.reason} ·{" "}
                    {(c.end - c.start).toFixed(2)}s
                  </span>
                  <Action
                    variant="ghost"
                    className="textlink"
                    onClick={() =>
                      change({
                        cuts: timeline.cuts.filter((other) => other !== c),
                      })
                    }
                  >
                    Restore
                  </Action>
                </div>
              ))}
              {edit.cuts.length > 0 && (
                <Action
                  variant="ghost"
                  className="textlink"
                  onClick={() => change({ cuts: [] })}
                >
                  Restore all
                </Action>
              )}
              {available.length > edit.cuts.length && (
                <Action
                  variant="ghost"
                  className="textlink"
                  onClick={() => change({ cuts: suggested })}
                >
                  Apply suggested cuts
                </Action>
              )}
            </Disclosure>
          )}
          <Select
            label="Captions"
            items={[
              ["off", "Off"],
              ["burn", "Burn into video"],
              ["word", "Highlight words"],
              ["srt", "Separate SRT file"],
            ]}
            value={edit.captions}
            onChange={(v) => change({ captions: v as Edit["captions"] })}
          />
          {["word", "burn"].includes(edit.captions) && (
            <Select
              label="Caption style"
              items={captionThemes}
              value={edit.theme}
              onChange={(v) => change({ theme: v as Edit["theme"] })}
            />
          )}
          {edit.captions === "word" && (
            <Select
              label="Word animation"
              value={edit.motion || "none"}
              onChange={(v) => change({ motion: v as Edit["motion"] })}
              items={[
                ["pop", "Pop on speech"],
                ["pulse", "Pulse on speech"],
                ["reveal", "Progressive reveal"],
                ["none", "Color only"],
              ]}
            />
          )}
          {["word", "burn"].includes(edit.captions) && (
            <>
              <Select
                label="Text color"
                items={["white", "yellow", "cyan"]}
                value={edit.color}
                onChange={(v) => change({ color: v as Edit["color"] })}
              />
              <Select
                label="Position"
                items={["bottom", ["lower", "Lower third"], "middle", "top"]}
                value={edit.position}
                onChange={(v) => change({ position: v as Edit["position"] })}
              />
              <label>
                Size · {edit.size}
                <Range
                  label="Size"
                  value={edit.size}
                  min={10}
                  max={30}
                  change={(v) => change({ size: v })}
                />
              </label>
            </>
          )}
          <label>
            Opening headline · first 3s
            <Input
              aria-label="Opening headline"
              placeholder="Optional headline"
              value={edit.headline || ""}
              maxLength={80}
              onChange={(e) => change({ headline: e.target.value })}
            />
          </label>
          <SoundPanel
            busy={audioBusy}
            setBusy={setAudioBusy}
            duration={duration}
            edit={edit}
            change={change}
            hasAudio={!!m.audio && m.sound !== "silent"}
            project={project.id}
          />
          {m.audio && (
            <label className="switch">
              Balance speech on export
              <Switch
                checked={!!edit.master}
                onCheckedChange={(master) => change({ master })}
              />
            </label>
          )}
          <label>
            Original audio · {edit.volume}%
            <Range
              label="Original audio"
              value={edit.volume}
              disabled={!m.audio}
              change={(v) => change({ volume: v })}
            />
          </label>
          <Action
            variant="ghost"
            className="textlink"
            onClick={() => open("Template")}
          >
            Save as template
          </Action>
        </section>
      </div>
      <div className="panel timeline">
        <div className="row spread">
          <h3>Timeline · {clock(duration, true)}</h3>
          <div className="row">
            <Action variant="ghost" onClick={() => trim("start", time)}>
              Set in <kbd>I</kbd>
            </Action>
            <Action variant="ghost" onClick={() => trim("end", time)}>
              Set out <kbd>O</kbd>
            </Action>
            <Action
              variant="ghost"
              onClick={() => change({ start: 0, end: m.duration })}
            >
              Full source
            </Action>
          </div>
        </div>
        <div className="time-scale">
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <time key={t}>{clock(t * m.duration)}</time>
          ))}
        </div>
        <div className="track">
          <svg viewBox="0 0 1000 30" preserveAspectRatio="none" aria-hidden>
            <path d={captionPath} fill="#a698d2" opacity=".6" />
          </svg>
          <div
            style={{
              left: (edit.start / m.duration) * 100 + "%",
              width: ((edit.end - edit.start) / m.duration) * 100 + "%",
            }}
          />
          {edit.cuts.map((c) => (
            <div
              key={c.start}
              title={c.reason}
              style={{
                background: "#ff8177",
                border: "none",
                left: (c.start / m.duration) * 100 + "%",
                width: ((c.end - c.start) / m.duration) * 100 + "%",
              }}
            />
          ))}
          <i style={{ left: (time / m.duration) * 100 + "%" }} />
          <Range
            label="Playhead"
            value={time}
            max={m.duration}
            step={0.01}
            change={(v) => seek(v)}
          />
        </div>
        <div className="row bounds">
          {(["start", "end"] as const).map((k) => (
            <label key={k}>
              {k === "start" ? "In" : "Out"} · {clock(edit[k], true)}
              <Range
                label={k === "start" ? "In point" : "Out point"}
                value={edit[k]}
                max={m.duration}
                step={0.01}
                change={(v) => trim(k, v)}
              />
            </label>
          ))}
        </div>
      </div>
      {modal && (
        <Modal title={modal} close={() => show("")}>
          {error && <Problem message={error} />}
          <label>
            Name
            <Input
              maxLength={90}
              value={name}
              onChange={(e) => rename(e.target.value)}
            />
          </label>
          {modal === "Export" && (
            <p>
              MP4 · 1080 × {Math.round(1080 / ratio)} · {clock(duration, true)}{" "}
              · Captions {edit.captions}
            </p>
          )}
          {modal === "Export" && edit.voice && (
            <Voiceover
              label="Export voiceover"
              voice={edit.voice}
              duration={duration}
            />
          )}
          {modal === "Export" && (
            <p>
              Check rights for the footage, music and voice recordings before
              publishing. Editing alone cannot prevent a copyright claim.
            </p>
          )}
          {modal === "Export" &&
          project.linked &&
          project.rights === "Personal review" ? (
            <div className="problem">
              <Select
                label="Permission to export"
                value={project.rights}
                items={[
                  "Personal review",
                  "I own this recording",
                  "Licensed for editing",
                  "Public domain",
                ]}
                onChange={async (rights) => {
                  fail("");
                  try {
                    await send("/projects/" + project.id, { rights }, "patch");
                  } catch (e) {
                    fail((e as Error).message);
                  }
                }}
              />
            </div>
          ) : modal === "Export" &&
            project.linked &&
            m.audio &&
            edit.volume > 0 &&
            !project.audio_cleared ? (
            <div className="grid">
              <p>
                Original audio needs separate permission, including any
                background music.
              </p>
              <Button
                onClick={async () => {
                  fail("");
                  try {
                    await send(
                      "/projects/" + project.id,
                      { audio_cleared: true },
                      "patch",
                    );
                  } catch (e) {
                    fail((e as Error).message);
                  }
                }}
              >
                I have permission to use the original audio
              </Button>
              <Button onClick={() => change({ volume: 0 })}>
                Mute original audio
              </Button>
            </div>
          ) : (
            <Button
              $primary
              onClick={save}
              disabled={saving || !!audioBusy || !name.trim()}
            >
              {saving ? (
                <Pending>Saving…</Pending>
              ) : modal === "Export" ? (
                "Start export"
              ) : (
                "Save"
              )}
            </Button>
          )}
        </Modal>
      )}
    </>
  );
}
