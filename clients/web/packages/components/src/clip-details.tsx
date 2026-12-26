import { UploadClip } from "./upload";
import { VoiceLesson } from "./creator-voice";
import { Select } from "@studio/ui/select";
import { useRef, useState } from "react";
import { Link } from "react-router";
import {
  ChevronRight,
  Copy,
  Download,
  FileText,
  PenLine,
  Play,
  TriangleAlert,
} from "lucide-react";
import type { Draft, Job } from "@studio/types";
import { clock, media } from "@studio/utils";
import { Alert, AlertDescription, AlertTitle } from "@studio/ui/shadcn/alert";
import { Badge } from "@studio/ui/shadcn/badge";
import { Button } from "@studio/ui/shadcn/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@studio/ui/shadcn/dialog";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@studio/ui/shadcn/tabs";

type Recommendation = NonNullable<
  NonNullable<Job["result"]>["ranking"]
>[number];

export function ClipDetails({
  draft,
  onWatch,
  recommendation,
  rank,
}: {
  draft: Draft;
  onWatch: (at?: number) => void;
  recommendation?: Recommendation;
  rank: number;
}) {
  const [open, setOpen] = useState(false);
  const [chosen, choose] = useState<number>();
  const jump = useRef<number | undefined>(undefined);
  const { info } = draft;
  const { story, inspection, chapter, peak } = info;
  const notes = [
    ...new Set(
      [
        ...(info.checks ?? []),
        info.postNotice,
        info.speakerWarning,
        info.visualWarning,
        recommendation?.caution,
      ].filter(Boolean),
    ),
  ];
  const hasPost = !!(info.socialCaption || info.thumbnail || info.postNotice);
  const hasOpenings = !!(
    story?.comparison?.length || story?.alternatives?.length
  );
  function watch(at = Math.max(0, info.start - 4)) {
    jump.current = at;
    setOpen(false);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) {
          choose(undefined);
          document.querySelectorAll("video").forEach((v) => v.pause());
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline" className="clip-detail-trigger">
          <FileText /> Clip details{" "}
          <span className="sr-only">
            for {clock(info.start)} – {clock(info.end)}
          </span>
          {notes.length > 0 && (
            <span className="clip-note-count">
              <TriangleAlert />
              {notes.length} {notes.length === 1 ? "note" : "notes"}
            </span>
          )}
          <ChevronRight />
        </Button>
      </DialogTrigger>
      <DialogContent
        className="clip-dialog"
        aria-describedby={undefined}
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          (e.currentTarget as HTMLElement)
            .querySelector<HTMLElement>("[data-slot=dialog-title]")
            ?.focus();
        }}
        onCloseAutoFocus={(e) => {
          if (jump.current !== undefined) {
            e.preventDefault();
            onWatch(jump.current);
            jump.current = undefined;
          }
        }}
      >
        <DialogHeader>
          <DialogTitle tabIndex={-1}>Clip details</DialogTitle>
          <div className="clip-facts">
            <span>
              {clock(info.start)} – {clock(info.end)}
            </span>
            {info.outputSeconds != null && (
              <span>{info.outputSeconds.toFixed(1)}s</span>
            )}
            {info.genre && <span>{info.genre}</span>}
            <Badge variant="outline">Score {info.score}/100</Badge>
          </div>
        </DialogHeader>
        <Tabs defaultValue="summary" onValueChange={() => choose(undefined)}>
          <TabsList aria-label="Clip details">
            <TabsTrigger value="summary">Overview</TabsTrigger>
            {hasPost && <TabsTrigger value="post">Post</TabsTrigger>}
            {hasOpenings && (
              <TabsTrigger value="openings">Openings</TabsTrigger>
            )}
            <TabsTrigger value="production">Production</TabsTrigger>
          </TabsList>
          {hasPost && (
            <TabsContent value="post" forceMount className="clip-post-tab">
              <Post draft={draft} />
            </TabsContent>
          )}
          <TabsContent value="summary">
            <h3>{info.title}</h3>
            {notes.length > 0 && (
              <Alert role="note" className="clip-notes">
                <TriangleAlert />
                <AlertTitle>Review before export</AlertTitle>
                <AlertDescription>
                  {notes.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                </AlertDescription>
              </Alert>
            )}
            <section>
              <h4>Why this moment?</h4>
              <p>{info.reason}</p>
              {info.review && (
                <Badge
                  variant="outline"
                  className="editor-verdict"
                  data-context={
                    notes.length > 0 || info.review.endsWith("check context")
                  }
                >
                  {info.review === "Local editor · standalone"
                    ? "Local editor · Works without prior context"
                    : info.review}
                </Badge>
              )}
            </section>
            {story && (
              <section>
                <h4>
                  Story breakdown{" "}
                  <Badge variant="secondary">{story.kind}</Badge>
                </h4>
                <dl className="clip-story">
                  <div>
                    <dt>Opening · {story.hook}</dt>
                    <dd>{story.opening}</dd>
                  </div>
                  {story.turn && !story.ending?.startsWith(story.turn) && (
                    <div>
                      <dt>Turn</dt>
                      <dd>{story.turn}</dd>
                    </div>
                  )}
                  {story.ending && (
                    <div>
                      <dt>Ending</dt>
                      <dd>{story.ending}</dd>
                    </div>
                  )}
                </dl>
              </section>
            )}
            {recommendation && (
              <section>
                <h4>Gemini pick #{rank}</h4>
                <strong>{recommendation.headline}</strong>
                <p>{recommendation.reason}</p>
              </section>
            )}
            {chapter && (
              <section>
                <h4>Source chapter</h4>
                <p>
                  <strong>
                    {clock(chapter.start)} – {clock(chapter.end)}
                  </strong>
                  {chapter.terms.length > 0 &&
                    " · " + chapter.terms.join(" · ")}
                </p>
              </section>
            )}
            {peak != null && (
              <Button
                variant="outline"
                onClick={() => watch(Math.max(info.start, peak - 1))}
              >
                <Play />
                Watch peak activity · {clock(peak)}
              </Button>
            )}
          </TabsContent>
          {hasOpenings && (
            <TabsContent value="openings">
              <Openings
                draft={draft}
                watch={watch}
                chosen={chosen}
                choose={choose}
              />
            </TabsContent>
          )}
          <TabsContent value="production">
            <section>
              <h4>Framing</h4>
              <p>{info.note}</p>
              {info.pushIn && <p>Slow zoom in for the first 3 seconds.</p>}
              {!!info.cuts?.length && (
                <p>
                  {info.cuts.length} pacing{" "}
                  {info.cuts.length === 1 ? "edit" : "edits"}. Restore removed
                  sections in Pacing.
                </p>
              )}
            </section>
            <section>
              <h4>Captions and audio</h4>
              <p>
                {info.captions === "off"
                  ? "Captions off"
                  : info.captionLanguage === "en"
                    ? "English translation"
                    : info.captionLanguage === "roman"
                      ? "Roman Hindi"
                      : "Original captions"}
              </p>
              {info.master && <p>Balanced audio</p>}
            </section>
            {inspection && (
              <section>
                <h4>Preview inspection</h4>
                <p>
                  Checked <strong>{inspection.frames} preview frames</strong>
                  {inspection.audio ? " and audio" : ""}.
                </p>
                {inspection.verdict === "OK" && !notes.length && (
                  <p>The local model flagged no issues.</p>
                )}
                {inspection.repair && <p>{inspection.repair}</p>}
              </section>
            )}
            {(info.observation || !!info.subjects?.length) && (
              <section>
                <h4>Visual estimate</h4>
                {info.observation && (
                  <p>
                    {info.observation}
                    {!/[.!?…।]$/.test(info.observation.trim()) && "…"}
                  </p>
                )}
                {!!info.subjects?.length && (
                  <p>
                    <strong>In frame</strong> · {info.subjects.join(", ")}
                  </p>
                )}
                {info.visualModel && (
                  <Badge variant="secondary">{info.visualModel}</Badge>
                )}
              </section>
            )}
          </TabsContent>
        </Tabs>
        <DialogFooter>
          <Button variant="outline" onClick={() => watch()}>
            <Play />
            Watch in context
          </Button>
          <Button asChild>
            <Link
              to={
                "edit?draft=" +
                draft.id +
                (chosen === undefined ? "" : "&opening=" + chosen + "#opening")
              }
            >
              <PenLine />
              {chosen === undefined ? "Edit clip" : "Use this opening"}
            </Link>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Openings({
  draft,
  watch,
  chosen,
  choose,
}: {
  draft: Draft;
  chosen?: number;
  choose: (at: number) => void;
  watch: (at: number) => void;
}) {
  const story = draft.info.story!;
  const current = story.comparison?.find((o) => o.start === chosen);
  return (
    <>
      <section>
        <h4>
          {story.comparison?.length
            ? "Compare openings"
            : "Alternative openings"}
        </h4>
        {story.comparison?.map((option, i) => (
          <div key={option.start} className="clip-option">
            <Button
              variant={chosen === option.start ? "default" : "outline"}
              onClick={() =>
                option.video ? choose(option.start) : watch(option.start)
              }
              title={
                option.video ? "Preview opening" : "Watch in original video"
              }
              aria-pressed={chosen === option.start}
            >
              <Play />
              {String.fromCharCode(65 + i)} · {clock(option.start)}
            </Button>
            <div>
              <p>{option.text}</p>
              <small>
                {option.start === story.recommendedStart && (
                  <strong>Recommended · </strong>
                )}
                {option.reason} {option.notice}
                {!option.video && " · Watch in original"}
              </small>
            </div>
          </div>
        ))}
        {current?.video && (
          <video
            key={current.video}
            src={media(current.video)}
            controls
            autoPlay
            playsInline
            aria-label="Opening preview"
          />
        )}
      </section>
      {!!story.alternatives?.length && (
        <section>
          <h4>Watch in the original</h4>
          {story.alternatives.map((o) => (
            <Button
              key={o.start}
              onClick={() => watch(o.start)}
              variant="ghost"
              className="opening-preview"
            >
              <Play />
              {clock(o.start)} · {o.text}
            </Button>
          ))}
          <Link className="textlink" to={"edit?draft=" + draft.id + "#opening"}>
            Try another opening <ChevronRight size={14} />
          </Link>
        </section>
      )}
    </>
  );
}

function Post({ draft }: { draft: Draft }) {
  const { info } = draft;
  const [status, setStatus] = useState("");
  const [platform, setPlatform] = useState<"youtube" | "instagram" | "tiktok">(
    "youtube",
  );
  const [title, setTitle] = useState(info.title);
  const text = info.captionsByPlatform?.[platform] || info.socialCaption || "";
  const caption =
    text === info.title ||
    (platform === "instagram" &&
      text.startsWith(info.title) &&
      text.slice(info.title.length).trim() === info.socialCaption)
      ? title + text.slice(info.title.length)
      : text;
  async function copy(text: string, label: string) {
    setStatus("");
    try {
      await navigator.clipboard.writeText(text);
      setStatus(label + " copied");
    } catch {
      setStatus("Clipboard unavailable. Select the text to copy it manually.");
    }
  }
  return (
    <>
      <div className="row spread">
        <h3>Post details</h3>
        <UploadClip draft={draft} title={title} preferred={platform} />
      </div>
      {info.postNotice && (
        <Alert role="note" className="clip-notes">
          <TriangleAlert />
          <AlertDescription>{info.postNotice}</AlertDescription>
        </Alert>
      )}
      <div className="clip-post">
        <div className="post-copy">
          <div role="status" className="post-status">
            {status}
          </div>
          <section>
            <div className="row spread">
              <h4>Title</h4>
              <Button
                size="sm"
                variant="ghost"
                aria-label="Copy title"
                onClick={() => copy(title, "Title")}
              >
                <Copy /> Copy
              </Button>
            </div>
            <h3 dir="auto">{title}</h3>
            {info.headlines && info.headlines.length > 1 && (
              <Select
                label="Ranked titles"
                value={title}
                items={info.headlines.map(
                  (h, i) =>
                    [
                      h.title,
                      (i === 0 ? "Top pick" : "#" + (i + 1)) + " · " + h.title,
                    ] as [string, string],
                )}
                onChange={(v) => {
                  setTitle(v);
                  setStatus("");
                }}
              />
            )}
          </section>
          {caption && (
            <section>
              <div className="row spread">
                <h4>Social caption</h4>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Copy caption"
                  onClick={() => copy(caption, "Caption")}
                >
                  <Copy /> Copy
                </Button>
              </div>
              {info.captionsByPlatform && (
                <Select
                  label="Platform"
                  value={platform}
                  items={[
                    ["youtube", "YouTube Shorts"],
                    ["instagram", "Instagram Reels"],
                    ["tiktok", "TikTok"],
                  ]}
                  onChange={(v) => {
                    setPlatform(v as typeof platform);
                    setStatus("");
                  }}
                />
              )}
              <p dir="auto" className="platform-caption">
                {caption}
              </p>
            </section>
          )}
        </div>
        {info.thumbnail && (
          <figure>
            <img
              src={media(info.thumbnail)}
              alt={
                "Clip thumbnail" +
                (info.coverText ? " · " + info.coverText : "")
              }
            />
            <Button asChild size="sm" variant="outline">
              <a download href={media(info.thumbnail) + "&download=true"}>
                <Download /> Save thumbnail
              </a>
            </Button>
          </figure>
        )}
      </div>
      {info.creatorStyle && (
        <Badge variant="outline">Voice · {info.creatorStyle.name}</Badge>
      )}
      <VoiceLesson
        title={title}
        caption={caption}
        creator={info.creatorStyle?.name}
      />
    </>
  );
}
