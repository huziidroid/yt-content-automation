import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { useState } from "react";
import { Play, Check, Copy } from "lucide-react";
import { Button, Problem } from "@studio/ui";
import { send, notify, act } from "@studio/core";
import { clock } from "@studio/utils";
import type { Detail } from "@studio/types";
import { Player } from "./source";
import { useNavigate } from "react-router";

export function Cuts({ p }: { p: Detail }) {
  const [dirty, mark] = useState(false);
  const [selected, select] = useState(() =>
    Math.max(0, (Number(location.hash.match(/^#clip=(\d+)$/)?.[1]) || 1) - 1),
  );
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const navigate = useNavigate();
  const cuts = p.cuts;
  const video = p.origin?.info;
  if (!cuts?.length || !video) return null;
  const index = selected < cuts.length ? selected : 0;
  const clip = cuts[index];
  const path = "/projects/" + p.id;
  const fragment = "#clip=" + (index + 1);
  return (
    <section className="panel streaming">
      <div className="row spread">
        <h2>
          {cuts.length} streaming {cuts.length === 1 ? "clip" : "clips"}
        </h2>
        <Button
          disabled={busy || dirty}
          onClick={() =>
            act(async () => {
              await navigator.clipboard.writeText(
                location.origin + location.pathname + fragment,
              );
              notify("Local clip link copied");
            })
          }
        >
          <Copy size={15} />
          Copy local link
        </Button>
      </div>
      <div className="cuts">
        <div>
          <Player
            video={video}
            start={clip.start}
            end={clip.end}
            key={clip.start + "-" + clip.end}
          />
          <h3>{clip.title}</h3>
          <form
            key={index + "-" + clip.start + "-" + clip.end}
            onChange={() => mark(true)}
            onSubmit={async (e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              wait(true);
              fail("");
              try {
                await send(
                  path + "/cuts/" + index,
                  {
                    start: Number(data.get("start")),
                    end: Number(data.get("end")),
                  },
                  "patch",
                );
                mark(false);
                notify("Trim saved");
              } catch (e) {
                fail((e as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            <label>
              Start (s)
              <Input
                name="start"
                type="number"
                required
                min={0}
                max={video.duration || undefined}
                defaultValue={clip.start}
              />
            </label>
            <label>
              End (s)
              <Input
                name="end"
                type="number"
                required
                min={1}
                max={video.duration || undefined}
                defaultValue={clip.end}
              />
            </label>
            <Button disabled={busy}>
              <Check size={16} />
              Save trim
            </Button>
          </form>
          {error && <Problem message={error} />}
          {dirty && <p role="status">Save your trim before switching clips.</p>}
          {p.media &&
            (clip.end > p.media.duration ? (
              <Problem message="Shorten the clip to fit the recording." />
            ) : (
              <Button
                $primary
                disabled={busy || dirty}
                onClick={() => navigate(path + "/edit?cut=" + index)}
              >
                Edit & export
              </Button>
            ))}
        </div>
        <div className="cut-list">
          {cuts.map((item, i) => (
            <Action
              variant="ghost"
              disabled={busy || dirty}
              key={i}
              aria-pressed={i === index}
              onClick={() => {
                select(i);
                fail("");
                history.replaceState(history.state, "", "#clip=" + (i + 1));
              }}
            >
              <Play size={16} />
              <span>
                {item.title}
                <small>
                  {clock(item.start)} – {clock(item.end)} · {item.kind}
                </small>
              </span>
            </Action>
          ))}
        </div>
      </div>
      <p>
        {clip.kind === "Chapter"
          ? "Based on the creator’s chapter markers."
          : "No usable chapter markers. These samples span the video."}{" "}
        Plays from YouTube.{" "}
        {p.media
          ? ""
          : "Streaming clips can be trimmed and replayed here. MP4 export is unavailable."}
      </p>
    </section>
  );
}
