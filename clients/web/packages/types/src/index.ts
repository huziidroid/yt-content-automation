import type { components } from "./openapi";
export type Cue = components["schemas"]["Cue"];
export type Edit = Omit<Required<components["schemas"]["Edit"]>, "cues"> & {
  cues: Cue[];
};
export type Style = Omit<
  Edit,
  | "start"
  | "end"
  | "cues"
  | "focus"
  | "headline"
  | "cuts"
  | "bed"
  | "bedVolume"
  | "voice"
  | "sweep"
  | "duck"
  | "denoise"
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
  sound?: "audible" | "silent" | "missing";
};
export type Project = {
  id: string;
  title: string;
  cuts?: { title: string; start: number; end: number; kind: string }[] | null;
  deleted_at?: string | null;
  linked?: boolean;
  audio_cleared?: boolean;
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
    review?: { frames: number; notes: string[] };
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
    rankLanguage?: string | null;
    watchTieBreak?: boolean;
    watchRanking?: { ready: boolean; changed: boolean };
    localRanker?: {
      recordings: number;
      minimum: number;
      ready: boolean;
      changed: boolean;
    } | null;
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
    reviewReason?: string;
    revision?: string;
    previewJob?: string;
    socialCaption?: string;
    headlines?: { title: string; score: number }[];
    captionsByPlatform?: Record<"youtube" | "instagram" | "tiktok", string>;
    creatorStyle?: { name: string };
    coverStyle?: string;
    coverText?: string;
    thumbnail?: string;
    poster?: string;
    thumbnailAt?: number;
    postNotice?: string;
    headline?: string;
    review?: string;
    observation?: string;
    visualWarning?: string;
    visualModel?: string;
    speakerWarning?: string;
    captionLanguage?: "source" | "en" | "roman";
    genre?: string;
    chapter?: {
      start: number;
      end: number;
      terms: string[];
      question: string;
    } | null;
    checks?: string[];
    outputSeconds?: number;
    size?: number;
    pushIn?: boolean;
    inspection?: {
      frames: number;
      repair?: string;
      audio: boolean;
      verdict?: string;
    };
    position?: Edit["position"];
    master?: boolean;
    story?: {
      kind: string;
      opening: string;
      turn: string;
      ending: string;
      hook: string;
      recommendedStart?: number;
      comparison?: {
        start: number;
        text: string;
        reason: string;
        video?: string;
        notice?: string;
      }[];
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
  canRecover?: boolean;
  generation?: {
    profileVersion?: number;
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
export type Niche = {
  id: string;
  name: string;
  version: number;
  archived: boolean;
  profile: {
    category: string;
    topics: string;
    audience: string;
    language: string;
    objective: string;
    instructions: string;
  };
};
export type Status = {
  niche: Niche;
  worker: boolean;
  model: boolean;
  editorial?: boolean;
  hindi?: boolean;
  vision?: boolean;
  studioVision?: boolean;
  speaker?: boolean;
  modelPath: string;
  storage: string;
  memory: { percent: number; total: number; available: number };
  ffmpeg: boolean;
  free: number;
  youtube: boolean;
  settings: Record<string, string>;
};
