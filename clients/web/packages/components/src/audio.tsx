import { scopeQuery } from "@studio/utils";
import { useState, useRef, useLayoutEffect } from "react";
import type { Edit } from "@studio/types";
import { act, send, useData } from "@studio/core";
import { Disclosure, Range } from "@studio/ui";
import { Button } from "@studio/ui/shadcn/button";
import { Switch } from "@studio/ui/shadcn/switch";
import { Textarea } from "@studio/ui/shadcn/textarea";
import { Select } from "@studio/ui/select";
import { Upload, AudioLines } from "lucide-react";

export function Voiceover({
  voice,
  duration,
  label = "Voiceover",
}: {
  voice: string;
  duration: number;
  label?: string;
}) {
  const [voiceLength, remember] = useState<{ key: string; seconds: number }>();
  return (
    <>
      {" "}
      <audio
        aria-label={label}
        preload="metadata"
        onLoadedMetadata={(e) =>
          remember({ key: voice, seconds: e.currentTarget.duration })
        }
        controls
        src={"/api/v1/sound/" + voice + scopeQuery}
      />
      {voiceLength &&
        voiceLength.key === voice &&
        voiceLength.seconds > duration + 0.05 && (
          <p role="alert">
            The voiceover runs {(voiceLength.seconds - duration).toFixed(1)}{" "}
            seconds past the end. Shorten the script or extend the clip to keep
            the ending.
          </p>
        )}
    </>
  );
}

export function SoundPanel({
  busy,
  setBusy,
  edit,
  change,
  hasAudio,
  duration,
  project,
}: {
  busy: string;
  setBusy: (label: string) => void;
  edit: Edit;
  change: (value: Partial<Edit>) => void;
  hasAudio: boolean;
  duration: number;
  project: string;
}) {
  const { data: library } = useData<{
    tracks: Record<string, string>;
    sources: Record<string, [string, number]>;
  }>("/sound");
  const credit = library?.sources?.[edit.bed];
  const [error, fail] = useState("");
  const [text, write] = useState(""),
    [language, choose] = useState("en");
  const [sample, setSample] = useState<{ edit: Edit; src: string }>();
  const latest = useRef(change);
  useLayoutEffect(() => {
    latest.current = change;
  }, [change]);

  const input = useRef<HTMLInputElement>(null);
  const tracks: [string, string][] = [
    ["", "No music"],
    ...Object.entries(library?.tracks ?? {}).filter(([id]) => id !== "sweep"),
  ];
  if (edit.bed && !tracks.some(([k]) => k === edit.bed))
    tracks.push([edit.bed, "Imported track"]);
  function perform(label: string, fn: () => Promise<void>) {
    setBusy(label);
    fail("");
    act(async () => {
      try {
        await fn();
      } catch (e) {
        fail(e instanceof Error ? e.message : "Could not prepare the audio.");
      } finally {
        setBusy("");
      }
    });
  }
  return (
    <Disclosure title="Sound & voiceover">
      <div className="sound-controls">
        {!hasAudio && (
          <p>This clip has no original sound. Add narration, music or both.</p>
        )}
        {hasAudio && (
          <label className="switch">
            Reduce background noise
            <Switch
              checked={edit.denoise}
              onCheckedChange={(denoise) => change({ denoise })}
            />
          </label>
        )}
        <Select
          label="Background music"
          items={tracks}
          value={edit.bed}
          onChange={(bed) => change({ bed })}
        />
        {credit && (
          <small>
            Rendered on this Mac from a{" "}
            <a href={credit[0]} target="_blank" rel="noreferrer">
              public-domain score, {credit[1]}
            </a>
            .
          </small>
        )}
        <input
          hidden
          type="file"
          ref={input}
          accept=".mp3,.wav,.aiff,.m4a,.flac,.ogg"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            const form = new FormData();
            form.append("file", file);
            perform("Reading track…", async () => {
              const { key } = await send<{ key: string }>(
                "/sound/upload",
                form,
              );
              latest.current({ bed: key });
            });
          }}
        />
        <Button
          variant="outline"
          disabled={!!busy}
          onClick={() => input.current?.click()}
        >
          <Upload size={16} /> Import audio
        </Button>
        {edit.bed && (
          <>
            <label>
              Music level · {edit.bedVolume}%
              <Range
                label="Music level"
                value={edit.bedVolume}
                change={(bedVolume) => change({ bedVolume })}
              />
            </label>
            {(hasAudio || edit.voice) && (
              <label className="switch">
                Lower music under speech
                <Switch
                  checked={edit.duck}
                  onCheckedChange={(duck) => change({ duck })}
                />
              </label>
            )}
          </>
        )}
        <label className="switch">
          Opening sweep effect
          <Switch
            checked={edit.sweep}
            onCheckedChange={(sweep) => change({ sweep })}
          />
        </label>
        <Select
          label="Voice on this Mac"
          items={[
            ["en", "English · Samantha"],
            ["hi", "Hindi · Lekha"],
          ]}
          value={language}
          onChange={choose}
        />
        <Textarea
          aria-label="Voiceover script"
          placeholder="Type narration for this clip"
          value={text}
          maxLength={1200}
          onChange={(e) => write(e.target.value)}
        />
        <Button
          variant="outline"
          disabled={!!busy || !text.trim()}
          onClick={() =>
            perform("Creating voiceover…", async () => {
              const { key } = await send<{ key: string }>("/sound/narration", {
                text,
                language,
              });
              latest.current({ voice: key });
            })
          }
        >
          {edit.voice ? "Replace voiceover" : "Create voiceover"}
        </Button>
        {edit.voice && (
          <>
            <Voiceover voice={edit.voice} duration={duration} />
            <Button variant="ghost" onClick={() => change({ voice: "" })}>
              Remove voiceover
            </Button>
          </>
        )}
        <small>
          Narration starts at the first frame. Music loops to fit. Use the mix
          preview to hear export settings.
        </small>
        <Button
          disabled={
            !!busy ||
            !(
              (hasAudio && edit.volume) ||
              (edit.bed && edit.bedVolume) ||
              edit.voice ||
              edit.sweep
            )
          }
          onClick={() =>
            perform("Mixing…", async () => {
              const { src } = await send<{ src: string }>(
                "/sound/preview/" + project,
                { ...edit, cues: [] },
              );
              setSample({ src, edit });
            })
          }
        >
          <AudioLines size={16} />
          Preview first 12 seconds
        </Button>
        {busy && <span role="status">{busy}</span>}
        {error && <p role="alert">{error}</p>}
        {sample?.edit === edit && (
          <audio
            aria-label="Mix preview"
            key={sample.src}
            controls
            src={sample.src}
          />
        )}
      </div>
    </Disclosure>
  );
}
