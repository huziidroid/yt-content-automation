import { useState } from "react";
import { send, useData, notify } from "@studio/core";
import { Problem, Button, Pending, Modal } from "@studio/ui";
import { Card, CardTitle, CardDescription } from "@studio/ui/shadcn/card";
import { Field, FieldLabel, FieldDescription } from "@studio/ui/shadcn/field";
import { Input } from "@studio/ui/shadcn/input";
import { Badge } from "@studio/ui/shadcn/badge";
import type { Draft } from "@studio/types";

type Channel = { name?: string; error?: string; next?: number };
export function ChannelSettings() {
  const { data, error, refetch } = useData<Channel>("/analytics");
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState("");
  const [warning, warn] = useState("");
  const [confirm, ask] = useState(false);
  async function update(action: string) {
    setBusy(action);
    warn("");
    try {
      if (action === "connect" && (!file || file.size > 16384))
        throw Error("Choose a Google Desktop OAuth JSON file under 16 KB.");
      const body =
        action === "connect" ? { desktop: await file!.text() } : undefined;
      const result = await send<Channel>("/analytics/" + action, body);
      ask(false);
      setFile(undefined);
      if (!result.error)
        notify(
          action === "disconnect"
            ? "Channel disconnected"
            : action === "connect"
              ? "YouTube Analytics connected"
              : "Channel report checked",
        );
    } catch (e) {
      warn((e as Error).message);
      ask(false);
    } finally {
      setBusy("");
    }
  }
  return (
    <Card className="panel channel">
      <div className="row spread">
        <CardTitle>YouTube Analytics</CardTitle>
        <Badge className={data?.name ? "ready" : ""} variant="outline">
          {data?.name || "Not connected"}
        </Badge>
      </div>
      <CardDescription>
        Learn which openings keep viewers watching. Only clips you link to your
        channel count. Public source videos are excluded.
      </CardDescription>
      {error ? (
        <Problem
          message="Cannot check the channel connection."
          retry={refetch}
        />
      ) : data?.name ? (
        <>
          <p>Read-only · Last 28 days · Updated daily</p>
          <div className="row actions">
            <Button disabled={!!busy} onClick={() => update("refresh")}>
              {busy === "refresh" ? (
                <Pending>Refreshing…</Pending>
              ) : (
                "Refresh metrics"
              )}
            </Button>
            <Button
              disabled={!!busy}
              className="destructive"
              onClick={() => ask(true)}
            >
              Disconnect
            </Button>
          </div>
        </>
      ) : (
        <>
          <Field>
            <FieldLabel htmlFor="oauth">Desktop OAuth client</FieldLabel>
            <Input
              type="file"
              id="oauth"
              accept=".json,application/json"
              disabled={!!busy}
              onChange={(e) => {
                setFile(e.target.files?.[0]);
                warn("");
              }}
            />
            <FieldDescription>
              Choose the desktop client JSON from Google Cloud with YouTube Data
              and Analytics enabled. Google opens in your browser. Your
              authorization is saved in macOS Keychain.
            </FieldDescription>
          </Field>
          <Button disabled={!file || !!busy} onClick={() => update("connect")}>
            {busy ? (
              <Pending>Waiting for Google…</Pending>
            ) : (
              "Connect YouTube Analytics"
            )}
          </Button>
        </>
      )}
      {(warning || data?.error) && (
        <Problem message={warning || data!.error!} />
      )}
      {confirm && (
        <Modal title="Disconnect YouTube Analytics?" close={() => ask(false)}>
          <p>
            This clears the saved authorization, published video links and
            retention data on this Mac. Videos on YouTube will stay as they are.
          </p>
          <div className="row spread">
            <Button onClick={() => ask(false)}>Cancel</Button>
            <Button
              className="danger"
              disabled={!!busy}
              onClick={() => update("disconnect")}
            >
              Disconnect and clear
            </Button>
          </div>
        </Modal>
      )}
    </Card>
  );
}

export function Published({ draft }: { draft: Draft }) {
  const [open, show] = useState(false);
  const [busy, wait] = useState(false);
  const [warning, warn] = useState("");
  const [url, set] = useState("");
  async function save() {
    wait(true);
    warn("");
    try {
      const result = await send<Channel>("/analytics/clips/" + draft.id, {
        url: draft.youtube_video ? "" : url.trim(),
      });
      notify(
        result.error ||
          (draft.youtube_video ? "Video unlinked" : "Published video linked"),
      );
      set("");
      show(false);
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <Button
        variant="ghost"
        className="textlink"
        onClick={() => {
          warn("");
          show(true);
        }}
      >
        {draft.youtube_video
          ? draft.retention != null
            ? draft.retention.toFixed(1) +
              "% watched · " +
              draft.views +
              " views"
            : "Linked · Waiting for metrics"
          : "Link published Short"}
      </Button>
      {open && (
        <Modal
          title={
            draft.youtube_video ? "Published Short" : "Link published Short"
          }
          close={() => !busy && show(false)}
        >
          {draft.youtube_video ? (
            <p>
              YouTube ID {draft.youtube_video} · Last 28 days. Unlinking removes
              this clip’s retention signal.
            </p>
          ) : (
            <Field>
              <FieldLabel htmlFor="published">Published video link</FieldLabel>
              <Input
                id="published"
                type="url"
                placeholder="https://youtube.com/shorts/…"
                value={url}
                onChange={(e) => set(e.target.value)}
              />
              <FieldDescription>
                Use this clip’s upload on your channel. Link only if you kept
                the same opening.
              </FieldDescription>
            </Field>
          )}
          {warning && <Problem message={warning} />}
          <div className="row spread">
            <Button disabled={busy} onClick={() => show(false)}>
              Cancel
            </Button>
            <Button
              $primary
              disabled={busy || (!draft.youtube_video && !url.trim())}
              onClick={save}
            >
              {busy ? (
                <Pending>Checking…</Pending>
              ) : draft.youtube_video ? (
                "Unlink"
              ) : (
                "Link and sync"
              )}
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}
