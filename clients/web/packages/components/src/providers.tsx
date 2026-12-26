import { Input } from "@studio/ui/shadcn/input";
import { Disclosure } from "@studio/ui";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Button, Problem, Pending, Modal } from "@studio/ui";
import { Select } from "@studio/ui/select";
import { send, useData, notify, act } from "@studio/core";
import type { Detail, Draft } from "@studio/types";

type Catalog = {
  connected: string[];
  shots: string[];
  reviewer: string;
  budget: number;
  activity: {
    id: string;
    model: string;
    created: string;
    state: string;
    estimate: number;
    billed: number | null;
    remote?: string;
  }[];
  reserved: number;
};
type Quote = {
  id: string;
  payload: unknown;
  endpoint: string;
  provider: string;
  cents: number;
};
const dollars = (cents: number) => "$" + (cents / 100).toFixed(2);
function Connection({ name, connected }: { name: string; connected: boolean }) {
  const [confirm, ask] = useState(false);
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  return (
    <form
      className="provider-key"
      id={"provider-key-" + name}
      onSubmit={async (e) => {
        e.preventDefault();
        if (connected && !confirm) {
          ask(true);
          return;
        }
        const form = e.currentTarget;
        const key = String(new FormData(form).get("key") || "");
        wait(true);
        fail("");
        try {
          await send(
            "/providers/connection/" + name,
            connected ? undefined : { key },
            connected ? "delete" : "put",
          );
          form.reset();
          notify(connected ? "Disconnected" : "Access checked and key saved");
        } catch (e) {
          fail((e as Error).message);
        } finally {
          wait(false);
          ask(false);
        }
      }}
    >
      <label>
        {name === "Google" ? "Google Gemini" : "fal · video models"}
        {connected ? (
          <span className="green"> · Connected</span>
        ) : (
          <Input
            type="password"
            name="key"
            autoComplete="off"
            placeholder="API key"
            required
          />
        )}
      </label>
      <Button disabled={busy}>
        {busy ? (
          <Pending>Checking…</Pending>
        ) : connected ? (
          "Disconnect"
        ) : (
          "Test & connect"
        )}
      </Button>
      {connected && confirm && (
        <Modal
          title={"Disconnect " + name + "?"}
          close={() => ask(false)}
          busy={busy}
        >
          <p>
            This removes the key from this Mac for every niche. New requests to
            this provider need a new key. Publishing and reports stay connected.
          </p>
          <div className="row actions">
            <Button type="button" disabled={busy} onClick={() => ask(false)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="destructive"
              form={"provider-key-" + name}
              disabled={busy}
            >
              {busy ? "Disconnecting…" : "Remove key"}
            </Button>
          </div>
        </Modal>
      )}
      {error && <Problem message={error} />}
    </form>
  );
}
export function Connections() {
  const { data, error } = useData<Catalog>("/providers");
  if (error)
    return (
      <Problem message="Connections unavailable. Check access to macOS Keychain." />
    );
  if (!data) return <Pending>Checking connections…</Pending>;
  return (
    <section className="panel">
      <h2>External models</h2>
      <p>
        Optional. Keys stay in macOS Keychain. Test access without generating
        anything. Review and approve each request in a project.
      </p>
      {["Google", "fal"].map((n) => (
        <Connection name={n} key={n} connected={data.connected.includes(n)} />
      ))}
      <p>Available to check · {data.shots.join(" · ")}</p>
      <form
        className="provider-key"
        onSubmit={(e) => {
          e.preventDefault();
          const cents = Math.round(
            Number(new FormData(e.currentTarget).get("limit")) * 100,
          );
          act(async () => {
            await send("/providers/budget", { cents }, "put");
            notify("Allowance updated");
          });
        }}
      >
        <label>
          Lifetime allowance (USD)
          <Input
            key={data.budget}
            name="limit"
            type="number"
            required
            defaultValue={data.budget / 100}
            min="0"
            max="1000"
            step=".01"
          />
        </label>
        <Button>Save limit</Button>
      </form>
      <p>
        {dollars(data.reserved)} reserved of {dollars(data.budget)}. Estimates
        include past approvals and uncertain submissions. Confirm actual charges
        with your provider.
      </p>
      {!!data.activity.length && (
        <Disclosure
          className="charges"
          title={<>Recent approvals and invoices</>}
        >
          <p>
            Enter the actual amount from the provider invoice. This updates your
            local allowance only. Enter zero only for confirmed no-charge
            requests.
          </p>
          {data.activity.map((a) => (
            <form
              key={a.id}
              className="provider-key"
              onSubmit={(e) => {
                e.preventDefault();
                const cents = Math.round(
                  Number(new FormData(e.currentTarget).get("amount")) * 100,
                );
                act(async () => {
                  await send(
                    "/providers/operations/" + a.id + "/invoice",
                    { cents },
                    "put",
                  );
                  notify("Invoice amount recorded");
                });
              }}
            >
              <div>
                <b>{a.model}</b>
                <p>
                  {new Date(a.created).toLocaleString()} · {a.state} ·{" "}
                  {dollars(a.estimate)} estimated
                </p>
                {a.remote && <code>{a.remote}</code>}
              </div>
              {["done", "review"].includes(a.state) && (
                <>
                  <label>
                    Invoice (USD)
                    <Input
                      type="number"
                      required
                      name="amount"
                      defaultValue={a.billed === null ? "" : a.billed / 100}
                      min={0}
                      step={0.01}
                      max={1000}
                    />
                  </label>
                  <Button>{a.billed === null ? "Reconcile" : "Update"}</Button>
                </>
              )}
            </form>
          ))}
        </Disclosure>
      )}
    </section>
  );
}
export function ProviderTools({ p, drafts }: { p: Detail; drafts: Draft[] }) {
  const [open, toggle] = useState(false);
  const [choice, choose] = useState("");
  const [prompt, set] = useState("");
  const [quote, preview] = useState<Quote | null>(null);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const { data } = useData<Catalog>(open ? "/providers" : "");
  const navigate = useNavigate();
  const items = data
    ? [
        ...(data.connected.includes("Google") ? [data.reviewer] : []),
        ...(data.connected.includes("fal") ? data.shots : []),
      ]
    : [];
  const model = items.includes(choice) ? choice : items[0];
  const review = model === data?.reviewer;
  const kept = drafts.filter((d) => d.decision === "keep");
  async function run() {
    wait(true);
    fail("");
    try {
      if (quote) {
        await send("/providers/quotes/" + quote.id + "/approve");
        navigate("/settings/queue");
      } else
        preview(
          await send<Quote>("/providers/quotes", {
            project: p.id,
            model,
            prompt: review ? prompt.slice(0, 240) : prompt,
            drafts: review ? kept.map((d) => d.id) : [],
          }),
        );
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Disclosure
      className="panel provider-tools"
      onOpenChange={toggle}
      title={<>External models · optional</>}
    >
      {model ? (
        <>
          <Select
            label="Model"
            value={model}
            items={items}
            onChange={(v) => {
              choose(v);
              set("");
              fail("");
            }}
          />
          {review ? (
            <>
              <p>
                Review {kept.length} kept clips with Gemini. Keep one to ten
                clips. Only the original transcript passages are included.
                Editor corrections are excluded. Gemini ranks the clips and
                suggests headlines and edits.
              </p>
              <label>
                Editorial goal · optional
                <Input
                  value={prompt}
                  onChange={(e) => set(e.target.value)}
                  placeholder="e.g. Stories that explain how to start a business"
                  maxLength={240}
                />
              </label>
            </>
          ) : (
            <label>
              Describe one silent shot
              <Input
                maxLength={1200}
                value={prompt}
                onChange={(e) => set(e.target.value)}
                placeholder="Describe the shot, camera and lighting"
              />
            </label>
          )}
          <Button
            disabled={
              busy ||
              (review ? !kept.length || kept.length > 10 : !prompt.trim())
            }
            onClick={run}
          >
            {busy ? <Pending>Checking price…</Pending> : "Preview request"}
          </Button>
          {!quote && error && <Problem message={error} />}
        </>
      ) : (
        <Link className="textlink" to="/settings/connectors#external">
          Connect Gemini or a video provider →
        </Link>
      )}
      {quote && (
        <Modal
          title="Approve external request"
          close={() => {
            if (!busy) {
              preview(null);
              fail("");
            }
          }}
        >
          <h3>
            {quote.provider} · {quote.endpoint}
          </h3>
          <p>
            Only the text and settings below leave this Mac. Provider retention
            and billing terms apply. Check your plan before sending.
          </p>
          {quote.provider === "fal" && (
            <p>
              The imported video will be silent. Models without an audio toggle
              may include audio in the provider result, which is discarded
              locally.
            </p>
          )}
          <pre className="payload">
            {JSON.stringify(quote.payload, null, 2)}
          </pre>
          <p>
            Estimated reservation {dollars(quote.cents)} · valid for 10 minutes.
            Actual billing can differ. Once submitted, this cannot be recalled.
          </p>
          {error && <Problem message={error} />}
          <Button $primary disabled={busy} onClick={run}>
            {busy ? "Reserving…" : "Approve once · " + dollars(quote.cents)}
          </Button>
        </Modal>
      )}
    </Disclosure>
  );
}
