import type { components } from "./openapi";
export type Cue = components["schemas"]["Cue"] & { original?: string };
export type Edit = Omit<Required<components["schemas"]["Edit"]>, "cues"> & {
  cues: Cue[];
};
export type Style = Omit<
  Edit,
  "start" | "end" | "cues" | "focus" | "headline" | "cuts"
>;
export type Media = {
  loopSeconds?: number;
  duration: number;
  fps: number;
  cover: string;
  playback: string;
  width: number;
  height: number;
  audio?: string;
};
export type Project = {
  id: string;
  title: string;
  cuts?: { title: string; start: number; end: number; kind: string }[] | null;
  deleted_at?: string | null;
  linked?: boolean;
  archived: boolean;
  source?: string;
  asset?: string;
  media?: Media;
  credit: string;
  rights: string;
  created: string;
};
export type Video = {
  music?: boolean;
  url: string;
  title: string;
  creator: string;
  chapters?: { start: number; title: string }[];
  image?: string;
  channel?: string;
  likes?: string;
  comments?: string;
  metric?: string;
  count?: number;
  duration?: number;
  date?: string;
};
export type Source = { id: string; info: Video; url: string; saved: boolean };
export type Library = {
  videos: Source[];
  creators: { name: string; channel: string }[];
};
export type Job = {
  retryable?: boolean;
  id: string;
  project: string;
  title: string;
  state: string;
  kind: string;
  stage: string;
  error?: string;
  progress: number;
  attempt: number;
  created: string;
  result?: {
    shot?: string;
    ranking?: {
      id: string;
      reason: string;
      headline: string;
      caution: string;
    }[];
    draft?: string;
    reason?: string;
    video?: string;
    subtitles?: string;
    count?: number;
    skipped?: number;
  };
};
export type Draft = {
  id: string;
  job: string;
  decision: string;
  youtube_video?: string | null;
  analytics_at?: string | null;
  views?: number | null;
  retention?: number | null;

  info: {
    review?: string;
    observation?: string;
    visualWarning?: string;
    speakerWarning?: string;
    captionLanguage?: "source" | "en";
    story?: {
      kind: string;
      opening: string;
      turn: string;
      ending: string;
      hook: string;
      recommendedStart?: number;
      comparison?: { start: number; text: string; reason: string }[];
      alternatives?: { start: number; text: string }[];
    } | null;
    subjects?: string[];
    peak?: number;
    theme?: Edit["theme"];
    cuts?: Edit["cuts"];
    preview: string;
    motion?: Edit["motion"];
    captions?: "burn" | "off" | "word";
    title: string;
    reason: string;
    score: number;
    editorialOrder?: number;
    start: number;
    end: number;
    ratio: Edit["ratio"];
    layout: Edit["layout"];
    x: number;
    note: string;
    focus?: Edit["focus"];
  };
};
export type Revision = {
  id: string;
  name: string;
  draft: string | null;
  created: string;
  edit: Edit;
};
export type Detail = Project & {
  generation?: {
    id: string;
    state: string;
    spoken?: string;
    corrected: boolean;
    options: Record<string, boolean | string | number>;
  };
  jobs: Job[];
  origin?: Source;
  filename: string;
  drafts: Draft[];
  revisions: Revision[];
};
export type Status = {
  worker: boolean;
  model: boolean;
  editorial?: boolean;
  hindi?: boolean;
  vision?: boolean;
  speaker?: boolean;
  modelPath: string;
  storage: string;
  memory: { percent: number; total: number; available: number };
  ffmpeg: boolean;
  free: number;
  youtube: boolean;
  settings: Record<string, string>;
};
