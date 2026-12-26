import { Problem } from "@studio/ui";
import { Button as Action } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@studio/ui/shadcn/tabs";
import { Select } from "@studio/ui/select";
import { Watch, ClipSettings, getClips, useOptions } from "./source";
import { memo, useState, useEffect, useRef, useMemo } from "react";
import { useNavigate, Link } from "react-router";
import { Bookmark, Search, Plus, Check, Play } from "lucide-react";
import {
  useExplore,
  restartExplore,
  useProjects,
  useLibrary,
  useStatus,
  act,
  send,
  notify,
} from "@studio/core";
import { Button, Title, Empty, Loading, Pending } from "@studio/ui";
import { clock, activeNiche } from "@studio/utils";
import type { Video } from "@studio/types";

export function Explore({ saved = false }: { saved?: boolean }) {
  const connection = useStatus();
  const status = connection.data;
  const [source, setSource] = useState("");
  const [query, setQuery] = useState(""),
    [q, search] = useState(""),
    [topic, setTopic] = useState(() => {
      const category = status?.niche.profile.category || "";
      return (
        (
          {
            Technology: "Science",
            Sports: "Sport",
            Comedy: "Comedy",
            Education: "Education",
            Entertainment: "Entertainment",
            Gaming: status?.youtube ? "Gaming" : "",
          } as Record<string, string>
        )[category] || ""
      );
    }),
    [region, setRegion] = useState(
      () =>
        localStorage.getItem("studio.explore.region." + activeNiche) ||
        (
          {
            "Asia/Karachi": "PK",
            "Asia/Kolkata": "IN",
            "Asia/Calcutta": "IN",
            "Europe/London": "GB",
            "Asia/Dubai": "AE",
            "Australia/Sydney": "AU",
            "America/Toronto": "CA",
          } as Record<string, string>
        )[Intl.DateTimeFormat().resolvedOptions().timeZone] ||
        "US",
    ),
    [language, setLang] = useState(""),
    [duration, setDuration] = useState(""),
    [trusted, setTrusted] = useState(false),
    [recent, setRecent] = useState(""),
    [channel, setChannel] = useState("");
  const [preview, show] = useState<Video | null>(null);
  const provider = source || (status?.youtube ? "youtube" : "archive");
  const youtube = provider === "youtube";

  useEffect(() => {
    if (saved || channel || (query.trim() && query.trim().length < 3)) return;
    const id = setTimeout(() => search(query.trim()), 550);
    return () => clearTimeout(id);
  }, [query, channel, saved]);
  const params = new URLSearchParams({
    provider,
    q,
    topic,
    region,
    language,
    channel,
  });
  const path =
    saved || !status || (youtube && !status.youtube)
      ? ""
      : "/explore?" + params;
  const api = useExplore(path);
  const pages = api.data?.pages;
  const feed = useMemo(() => {
    const seen = new Set<string>();
    return pages?.flatMap((page) =>
      page.items.filter((video) => {
        if (seen.has(video.url)) return false;
        seen.add(video.url);
        return true;
      }),
    );
  }, [pages]);
  const savedQuery = useLibrary();
  const library = savedQuery.data;
  const { data: projects } = useProjects();
  const navigate = useNavigate();
  const videos = saved
    ? library?.videos.filter((v) => v.saved).map((v) => v.info)
    : feed;
  const creators = library?.creators || [];
  const byUrl = new Map(library?.videos.map((video) => [video.url, video]));
  const bySource = new Map(
    projects
      ?.filter((project) => project.source)
      .map((project) => [project.source, project] as const)
      .reverse(),
  );
  const followedIds = new Set(creators.map((creator) => creator.channel));
  const items = videos?.filter(
    (v) =>
      (!trusted || followedIds.has(v.channel || v.creator)) &&
      (!duration ||
        (duration === "around"
          ? !!v.duration && v.duration >= 480 && v.duration <= 720
          : (v.duration || 0) >= +duration)) &&
      (!recent ||
        new Date(v.date || "").getTime() >
          Date.now() - Number(recent) * 86400000) &&
      (!saved ||
        (v.title + v.creator).toLowerCase().includes(query.toLowerCase())),
  );
  const [selected, choose] = useState<Video | null>(null);
  const options = useOptions();
  const bottom = useRef<HTMLDivElement>(null);
  const {
    hasNextPage,
    fetchNextPage,
    isFetchNextPageError,
    isFetchingNextPage,
  } = api;
  const paused = !!(preview || selected) || (!channel && query.trim() !== q);
  useEffect(() => {
    const node = bottom.current;
    if (
      !node ||
      !hasNextPage ||
      paused ||
      isFetchNextPageError ||
      !("IntersectionObserver" in window)
    )
      return;
    // Recheck after visible results grow, even if fast scrolling skipped a crossing.
    // An entirely filtered page leaves the manual button without requesting in a loop.
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) void fetchNextPage({ cancelRefetch: false });
      },
      { rootMargin: "0px 0px 500px 0px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [
    path,
    hasNextPage,
    fetchNextPage,
    paused,
    isFetchNextPageError,
    items?.length,
  ]);

  return (
    <>
      {selected && (
        <ClipSettings
          initial={options}
          source={selected.title}
          silent={!!selected.music}
          close={() => choose(null)}
          confirm={async (next) => {
            const p = await getClips(selected, next);
            navigate("/projects/" + p.id, { state: { options: next } });
          }}
        />
      )}
      {preview && (
        <Watch
          video={preview}
          close={() => show(null)}
          choose={() => {
            show(null);
            void choose(preview);
          }}
        />
      )}
      <Title
        text={saved ? "Saved" : "Explore"}
        sub={
          saved
            ? "Your saved sources and trusted creators."
            : "Discover popular footage and save ideas for your next project."
        }
      />
      <Tabs
        value={provider}
        onValueChange={(x) => {
          setSource(x);
          setLang("");
          setChannel("");
          setDuration("");
          setRecent("");
          setTopic("");
          setTrusted(false);
        }}
      >
        {!saved && (
          <TabsList aria-label="Video source">
            <TabsTrigger value="youtube">YouTube</TabsTrigger>
            <TabsTrigger value="archive">Internet Archive</TabsTrigger>
          </TabsList>
        )}
        <TabsContent
          value={provider}
          role={saved ? "region" : "tabpanel"}
          aria-label={saved ? "Saved videos" : undefined}
        >
          <form
            className="row search"
            onSubmit={(e) => {
              e.preventDefault();
              search(query.trim());
              setChannel("");
            }}
          >
            <Input
              aria-label="Find a video or creator"
              placeholder={
                youtube && !saved
                  ? "Search YouTube live…"
                  : "Search by video or creator"
              }
              type="search"
              value={query}
              onChange={(e) => {
                setChannel("");
                setQuery(e.target.value);
              }}
            />
            <Button $primary disabled={api.isLoading}>
              <Search size={16} /> {api.isLoading ? "Searching…" : "Search"}
            </Button>
          </form>
          {!saved && (
            <>
              <ToggleGroup
                type="single"
                aria-label="Topic"
                className="topic-options"
                spacing={1}
                value={topic || "all"}
                onValueChange={(v) => v && setTopic(v === "all" ? "" : v)}
              >
                {[
                  "",
                  "People",
                  "Comedy",
                  "Science",
                  ...(youtube ? ["Gaming", "Music"] : []),
                  "Sport",
                  "Education",
                  "Entertainment",
                  "News",
                ].map((x) => (
                  <ToggleGroupItem key={x} value={x || "all"}>
                    {x || "All topics"}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
              {youtube && !q && !channel && !language && (
                <p className="hint">
                  Popular in {region}
                  {!duration ? " · Featuring videos around 10 minutes" : ""}
                </p>
              )}
              {youtube && (
                <div className="formrow">
                  <Select
                    label="Region"
                    value={region}
                    items={["US", "PK", "IN", "GB", "AE", "CA", "AU"]}
                    onChange={(v) => {
                      localStorage.setItem(
                        "studio.explore.region." + activeNiche,
                        v,
                      );
                      setRegion(v);
                    }}
                  />
                  <Select
                    label="Language"
                    value={language}
                    items={[
                      ["", "Any"],
                      ["hi", "Hindi"],
                      ["en", "English"],
                      ["ur", "Urdu"],
                      ["pa", "Punjabi"],
                    ]}
                    onChange={setLang}
                  />
                  <Select
                    label="Duration"
                    value={duration}
                    items={[
                      ["", "Any"],
                      ["240", "4+ min"],
                      ["around", "Around 10 min · 8–12"],
                      ["600", "10+ min"],
                      ["1200", "20+ min"],
                    ]}
                    onChange={setDuration}
                  />
                  <Select
                    label="Published"
                    value={recent}
                    items={[
                      ["", "Anytime"],
                      ["7", "Past week"],
                      ["30", "Past month"],
                    ]}
                    onChange={setRecent}
                  />
                </div>
              )}
            </>
          )}
          {!!creators.length && (
            <div className="chips">
              <Action
                variant="ghost"
                aria-pressed={trusted}
                className={trusted ? "selected" : ""}
                onClick={() => setTrusted(!trusted)}
              >
                Trusted only
              </Action>
              {creators.map((c) => (
                <Action
                  variant="ghost"
                  key={c.channel}
                  onClick={() => {
                    setQuery(c.name);
                    const useId = youtube && c.channel.startsWith("UC");
                    search(useId ? "" : c.name);
                    setChannel(useId ? c.channel : "");
                  }}
                >
                  {c.name}
                </Action>
              ))}
            </div>
          )}
          {!saved && pages && (
            <p className="fresh">
              {pages.some((page) => page.stale)
                ? "Showing cached results"
                : "Updated"}{" "}
              {new Date(pages[0].updated).toLocaleTimeString()} ·{" "}
              {youtube ? "YouTube" : "Internet Archive"} · Play here or download
              and clip on your Mac with permission.
            </p>
          )}
          {saved && savedQuery.isLoading ? (
            <Loading message="Loading saved videos…" />
          ) : saved && savedQuery.error ? (
            <Problem
              message="Could not load your saved videos."
              retry={savedQuery.refetch}
            />
          ) : !saved && connection.error ? (
            <Empty>
              Studio unavailable{" "}
              <Button onClick={() => connection.refetch()}>Retry</Button>
            </Empty>
          ) : !saved && youtube && status && !status.youtube ? (
            <Empty>
              <Link className="new" to="/settings/connectors#youtube">
                Connect YouTube in Connectors
              </Link>
            </Empty>
          ) : !saved && (api.isLoading || !status) ? (
            <Loading
              message={
                "Finding videos on " +
                (youtube ? "YouTube" : "Internet Archive") +
                "…"
              }
            />
          ) : !saved && api.error && !pages ? (
            <Empty>
              {api.error.message}
              <Button onClick={() => api.refetch()}>Retry</Button>
              {youtube && (
                <Link className="textlink" to="/settings/connectors#youtube">
                  Check connection
                </Link>
              )}
            </Empty>
          ) : items?.length ? (
            <div className="studio-grid catalog">
              {items.map((v) => {
                const ref = byUrl.get(v.url);
                const used = ref && bySource.get(ref.id);
                const followed = followedIds.has(v.channel || v.creator);
                return (
                  <VideoCard
                    key={v.url}
                    v={v}
                    bookmarked={!!ref?.saved}
                    followed={followed}
                    projectId={used?.asset ? used.id : undefined}
                    show={show}
                    choose={choose}
                  />
                );
              })}
            </div>
          ) : !saved && hasNextPage ? null : (
            <Empty>
              {saved
                ? "Find videos in Explore to save here."
                : "No matching videos. Try a different filter."}
            </Empty>
          )}
          {!saved && pages && (
            <div className="explore-more" ref={bottom} aria-live="polite">
              {isFetchingNextPage ? (
                <Pending>Loading more videos…</Pending>
              ) : isFetchNextPageError &&
                (api.error as Error & { status?: number })?.status === 410 ? (
                <>
                  <span>{api.error?.message}</span>
                  <Action
                    variant="outline"
                    onClick={() => {
                      window.scrollTo({ top: 0 });
                      void restartExplore(path);
                    }}
                  >
                    Restart results
                  </Action>
                </>
              ) : isFetchNextPageError ? (
                <Problem
                  message={"Couldn’t load more videos. " + api.error?.message}
                  retry={() => fetchNextPage({ cancelRefetch: false })}
                />
              ) : hasNextPage ? (
                <>
                  {!items?.length && (
                    <span>No matches in these results yet.</span>
                  )}
                  <Action
                    variant="outline"
                    onClick={() => fetchNextPage({ cancelRefetch: false })}
                  >
                    Load more videos
                  </Action>
                </>
              ) : items?.length ? (
                <>
                  <span>You’ve reached the end.</span>
                  <Action
                    variant="ghost"
                    onClick={() => window.scrollTo({ top: 0 })}
                  >
                    Back to top
                  </Action>
                </>
              ) : null}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </>
  );
}

const VideoCard = memo(function VideoCard({
  v,
  bookmarked,
  followed,
  projectId,
  show,
  choose,
}: {
  v: Video;
  bookmarked: boolean;
  followed: boolean;
  projectId?: string;
  show: (video: Video) => void;
  choose: (video: Video) => void;
}) {
  return (
    <article className="card">
      <Action
        variant="ghost"
        className="thumb"
        aria-label={"Play " + v.title}
        onClick={() => show(v)}
      >
        {v.image && (
          <img
            loading="lazy"
            referrerPolicy="no-referrer"
            src={v.image}
            alt=""
          />
        )}
        {v.duration && <span className="duration">{clock(v.duration)}</span>}
        <div className="hover">
          <Play fill="currentColor" />
        </div>
      </Action>
      <div className="cardtext">
        <Action variant="ghost" className="clip-title" onClick={() => show(v)}>
          <h3 title={v.title}>{v.title}</h3>
        </Action>
        <Action
          variant="ghost"
          className="creator"
          title={followed ? "Remove creator" : "Save creator"}
          onClick={() =>
            act(() =>
              send(
                "/explore/creator?" +
                  new URLSearchParams({
                    name: v.creator,
                    channel: v.channel || v.creator,
                  }),
              ),
            )
          }
        >
          {followed ? <Check size={14} /> : <Plus size={14} />}
          {v.creator}
        </Action>
        <p>
          {v.music && <span className="tag">Video only</span>}{" "}
          {v.count != null && Number(v.count).toLocaleString()} {v.metric}
          {v.likes != null &&
            " · " + Number(v.likes).toLocaleString() + " likes"}
          {v.comments != null &&
            " · " + Number(v.comments).toLocaleString() + " comments"}
          {" · "}
          {v.date}
        </p>
        <div className="row spread actions">
          <Button onClick={() => choose(v)}>Get clips</Button>
          {projectId && (
            <Link className="textlink" to={"/projects/" + projectId}>
              Open
            </Link>
          )}
          <Action
            variant="ghost"
            className="iconbtn"
            aria-label={bookmarked ? "Unsave" : "Save"}
            onClick={() =>
              act(async () => {
                await send("/explore/save?saved=" + !bookmarked, v);
                notify(bookmarked ? "Removed from saved" : "Video saved");
              })
            }
          >
            <Bookmark fill={bookmarked ? "currentColor" : "none"} />
          </Action>
        </div>
      </div>
    </article>
  );
});
