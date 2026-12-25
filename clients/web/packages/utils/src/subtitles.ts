import type { Cue } from "@studio/types";

function seconds(stamp: string) {
  const fields = stamp.replace(",", ".").split(":").map(Number);
  if (
    fields.length !== 3 ||
    fields.some((n) => !Number.isFinite(n) || n < 0) ||
    fields[1] >= 60 ||
    fields[2] >= 60
  )
    throw new Error("Invalid SRT timestamp.");
  return fields[0] * 3600 + fields[1] * 60 + fields[2];
}

export function readSrt(text: string, duration: number): Cue[] {
  const cues: Cue[] = [];
  for (const block of text
    .trim()
    .replace(/\r/g, "")
    .split(/\n\s*\n/)) {
    const lines = block.split("\n");
    const i = lines.findIndex((line) => line.includes("-->"));
    if (i < 0) throw new Error("Choose an SRT with source timestamps.");
    const [a, b] = lines[i].split("-->").map((s) => seconds(s.trim()));
    const caption = lines
      .slice(i + 1)
      .join("\n")
      .trim();
    if (
      !caption ||
      b <= a ||
      b > duration + 0.05 ||
      a < (cues.at(-1)?.end ?? 0)
    )
      throw new Error("Check subtitle timing or overlap near " + lines[i]);
    cues.push({ start: a, end: Math.min(duration, b), text: caption });
  }
  return cues;
}
