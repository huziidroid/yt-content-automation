import { useState } from "react";
import { send, useData } from "@studio/core";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import { Select } from "@studio/ui/select";
import { Button } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Textarea } from "@studio/ui/shadcn/textarea";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@studio/ui/shadcn/accordion";

type Voice = {
  name: string;
  count: number;
  cover: string;
  titleWords: number;
  words: number;
  question: boolean;
};
const endpoint = "/creator-voices";
function items(voices?: Voice[]): [string, string][] {
  return (voices ?? []).map((v) => [v.name, v.name + " · " + v.count]);
}

export function VoiceSelect({
  value,
  onChange,
}: {
  value: string;
  onChange: (name: string) => void;
}) {
  const profiles = useData<Voice[]>(endpoint);
  if (!profiles.data?.length && !value) return null;
  const choices = items(profiles.data);
  if (value && !choices.some(([name]) => name === value))
    choices.push([value, value + " · unavailable"]);
  return (
    <Select
      label="Creator voice"
      value={value}
      onChange={onChange}
      items={[["", "Studio default"], ...choices]}
    />
  );
}

export function VoiceLesson({
  title,
  caption,
  creator,
}: {
  title: string;
  caption: string;
  creator?: string;
}) {
  const profiles = useData<Voice[]>(endpoint);
  const [selected, select] = useState(creator || "");
  const [name, rename] = useState("");
  const [editedTitle, setHeadline] = useState<string>();
  const [editedCaption, setExample] = useState<string>();
  const [customCover, setCover] = useState<string>();
  const headline = editedTitle ?? title;
  const example = editedCaption ?? caption;
  const [status, setStatus] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const profile = profiles.data?.find((v) => v.name === selected);
  const cover = customCover ?? profile?.cover ?? "auto";
  const missing = !!selected && !profile;
  async function save(remove = false) {
    setBusy(true);
    setStatus("");
    try {
      if (remove) {
        await send(
          endpoint + "?name=" + encodeURIComponent(selected),
          undefined,
          "delete",
        );
        select("");
        rename("");
        setCover("auto");
        setStatus("Voice removed. Existing posts are unchanged.");
      } else {
        const saved = await send<Voice>(endpoint, {
          name: selected || name,
          title: headline,
          caption: example,
          cover,
        });
        select(saved.name);
        setStatus(
          saved.name +
            " saved. Select this voice in Clip settings for future clips.",
        );
      }
    } catch (err) {
      setStatus((err as Error).message);
    } finally {
      setBusy(false);
      setConfirm(false);
    }
  }
  return (
    <Accordion type="single" collapsible>
      <AccordionItem value="voice">
        <AccordionTrigger>Teach a creator voice</AccordionTrigger>
        <AccordionContent>
          <div className="voice-lesson">
            <p>
              Use your own wording below. This Mac learns from up to 20 examples
              per voice. It saves style preferences, leaving this post
              unchanged.
            </p>
            <Select
              label="Voice profile"
              value={selected}
              items={[
                ["", "New voice"],
                ...items(profiles.data),
                ...(missing
                  ? [
                      [selected, selected + " · unavailable"] as [
                        string,
                        string,
                      ],
                    ]
                  : []),
              ]}
              onChange={(v) => {
                select(v);
                setStatus("");
                setConfirm(false);
                setCover(
                  profiles.data?.find((p) => p.name === v)?.cover ?? "auto",
                );
              }}
            />
            {!selected && (
              <label>
                Creator name
                <Input
                  value={name}
                  onChange={(e) => rename(e.target.value)}
                  placeholder="Channel or series"
                  maxLength={48}
                />
              </label>
            )}
            {profile && (
              <p>
                Typically {profile.titleWords} words per title · {profile.words}{" "}
                per caption · {profile.question ? "Questions" : "Statements"}
              </p>
            )}
            <label>
              Example title
              <Input
                value={headline}
                onChange={(e) => setHeadline(e.target.value)}
                maxLength={85}
              />
            </label>
            <label>
              Example caption
              <Textarea
                value={example}
                onChange={(e) => setExample(e.target.value)}
                maxLength={600}
              />
            </label>
            <div>
              <strong>Thumbnail style</strong>
              <ToggleGroup
                type="single"
                aria-label="Thumbnail style"
                value={cover}
                onValueChange={(v) => v && setCover(v)}
                className="cover-styles"
              >
                {[
                  ["auto", "Match genre"],
                  ["studio", "Studio"],
                  ["arcade", "Arcade"],
                  ["impact", "Impact"],
                ].map(([id, label]) => (
                  <ToggleGroupItem key={id} value={id}>
                    <span className={"swatch " + id} />
                    {label}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </div>
            <div className="row">
              <Button
                disabled={
                  busy ||
                  missing ||
                  !(selected || name.trim()) ||
                  headline.trim().length < 4 ||
                  example.trim().length < 8
                }
                onClick={() => save()}
              >
                {busy ? "Saving…" : "Save example"}
              </Button>
              {profile && (
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => (confirm ? save(true) : setConfirm(true))}
                >
                  {confirm ? "Confirm removal" : "Remove voice"}
                </Button>
              )}
              {confirm && (
                <Button variant="ghost" onClick={() => setConfirm(false)}>
                  Cancel
                </Button>
              )}
            </div>
            <span role="status">{status}</span>
          </div>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}
