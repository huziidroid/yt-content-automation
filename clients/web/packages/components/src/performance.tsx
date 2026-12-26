import { Disclosure } from "@studio/ui";
import { useState } from "react";
import { Link } from "react-router";
import { RefreshCw } from "lucide-react";
import { useData, useStatus, send, notify } from "@studio/core";
import { Button, Loading, Empty } from "@studio/ui";
type Counts = {
  at: string;
  views: number | null;
  likes: number | null;
  comments: number | null;
};
type Tracked = {
  id: string;
  title: string;

  url: string;
  samples: Counts[];
  error?: string;
};
const count = (n: number | null) => (n == null ? "—" : n.toLocaleString());
const stamp = (at: string) =>
  new Date(at).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

function Counters({ value }: { value: Counts }) {
  return (
    <div className="yt-counters">
      <span>
        <b>{count(value.views)}</b> views
      </span>
      <span>
        <b>{count(value.likes)}</b> likes
      </span>
      <span>
        <b>{count(value.comments)}</b> comments
      </span>
    </div>
  );
}

function History({ row }: { row: Tracked }) {
  const [expanded, setExpanded] = useState(false);
  const samples = row.samples.slice().reverse();
  return (
    <>
      {row.error && <p className="warn">{row.error}</p>}
      {samples.length ? (
        <Disclosure
          className="yt-log"
          onOpenChange={setExpanded}
          title={<>Updated {stamp(samples[0].at)} · Hourly history</>}
        >
          {!expanded ? null : samples.length === 1 ? (
            <p>The next reading will appear in about an hour.</p>
          ) : (
            <div className="yt-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Recorded</th>
                    <th>Views</th>
                    <th>Likes</th>
                    <th>Comments</th>
                  </tr>
                </thead>
                <tbody>
                  {samples.map((s) => (
                    <tr key={s.at}>
                      <td>{stamp(s.at)}</td>
                      <td>{count(s.views)}</td>
                      <td>{count(s.likes)}</td>
                      <td>{count(s.comments)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Disclosure>
      ) : (
        !row.error && <p>Waiting for the first YouTube update…</p>
      )}
    </>
  );
}

export function Performance({ source }: { source: string }) {
  const status = useStatus();
  const [busy, wait] = useState(false);
  const { data, isLoading, error, refetch } = useData<Tracked[]>(
    status.data?.youtube
      ? "/explore/performance" + (source ? "?source=" + source : "")
      : "",
    60000,
  );
  if (status.isLoading || isLoading) return <Loading />;
  if (!status.data?.youtube)
    return (
      <Link className="textlink" to="/settings/connectors#youtube">
        Connect YouTube for public video stats
      </Link>
    );
  if (error)
    return (
      <Empty>
        Couldn’t load YouTube history.{" "}
        <Button onClick={() => refetch()}>Retry</Button>
      </Empty>
    );
  const items = data || [];
  if (!items.length) return null;
  return (
    <section className="yt-stats panel">
      <div className="row spread">
        <h3>YouTube · Original video</h3>
        <div className="row">
          <Button
            disabled={busy}
            onClick={async () => {
              wait(true);
              try {
                const response = await send<{ message: string }>(
                  "/explore/performance/refresh" +
                    (source ? "?source=" + source : ""),
                );
                notify(response.message);
                await refetch();
              } catch (e) {
                notify((e as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            <RefreshCw size={14} />
            {busy ? "Updating…" : "Refresh"}
          </Button>
        </div>
      </div>
      {items.map((row) => {
        const latest = row.samples.at(-1);
        return (
          <div className="yt-stat-row" key={row.id}>
            {latest && <Counters value={latest} />}
            <History row={row} />
          </div>
        );
      })}
    </section>
  );
}
