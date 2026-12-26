import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import {
  Archive,
  ArrowRight,
  Briefcase,
  Check,
  ChevronsUpDown,
  Cpu,
  Gamepad2,
  GraduationCap,
  Inbox,
  Layers3,
  Laugh,
  Mic,
  Plus,
  Settings2,
  Sparkles,
  Trophy,
} from "lucide-react";
import { useData, useStatus, send, notify } from "@studio/core";
import { activeNiche } from "@studio/utils";
import type { Niche } from "@studio/types";
import { Loading, Modal, Problem, Disclosure } from "@studio/ui";
import { Select } from "@studio/ui/select";
import { Button } from "@studio/ui/shadcn/button";
import { Input } from "@studio/ui/shadcn/input";
import { Textarea } from "@studio/ui/shadcn/textarea";
import { Switch } from "@studio/ui/shadcn/switch";
import { ToggleGroup, ToggleGroupItem } from "@studio/ui/shadcn/toggle-group";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSeparator,
} from "@studio/ui/shadcn/dropdown-menu";

type Summary = Omit<Niche, "profile"> & { category: string };
const categories = {
  Gaming: Gamepad2,
  Technology: Cpu,
  Podcast: Mic,
  Education: GraduationCap,
  Business: Briefcase,
  Sports: Trophy,
  Comedy: Laugh,
  Entertainment: Sparkles,
  Custom: Layers3,
};
const directory = "/niches";
function enter(id: string, path = "/") {
  sessionStorage.setItem("studio.niche", id);

  // Destroy the query cache, players, editor state and open event stream together.
  window.location.replace(path);
}
window.addEventListener("pageshow", (event) => {
  if (event.persisted && activeNiche !== sessionStorage.getItem("studio.niche"))
    window.location.reload();
});

export function WorkspaceGate({ children }: { children: ReactNode }) {
  const list = useData<Summary[]>(directory, 15000);
  const [creating, setCreating] = useState(false);
  if (!list.data && !list.error) return <Loading />;
  if (!list.data)
    return (
      <div className="niche-start">
        <Problem message={list.error!.message} retry={list.refetch} />
      </div>
    );
  const available = list.data.filter((n) => !n.archived);
  if (available.some((n) => n.id === activeNiche))
    return <Ready>{children}</Ready>;
  const create = creating || !available.length;
  return (
    <div className="niche-start">
      <div className="niche-welcome">
        <div className="row niche-mark">
          <Layers3 />
          Reel Studio
        </div>
        <h1>{create ? "Create your niche" : "Choose a niche"}</h1>
        <p>
          Each niche has its own projects, clipping preferences and publishing
          accounts.
        </p>
        {create ? (
          <ProfileForm
            cancel={available.length ? () => setCreating(false) : undefined}
          />
        ) : (
          <div className="niche-stack">
            {available.map((n) => (
              <Button variant="outline" key={n.id} onClick={() => enter(n.id)}>
                {n.name}
                <ArrowRight />
              </Button>
            ))}
            <Button onClick={() => setCreating(true)}>
              <Plus />
              New niche
            </Button>
          </div>
        )}
        <Archives list={list.data} />
      </div>
    </div>
  );
}
function Ready({ children }: { children: ReactNode }) {
  const status = useStatus();
  if (
    status.error &&
    (!status.data ||
      (status.error as Error & { status?: number }).status === 404)
  )
    return (
      <div className="niche-start">
        <Problem
          message={
            "Couldn’t load this niche from the local API. " +
            status.error.message
          }
          retry={status.refetch}
        />
        <Button onClick={() => enter("")}>Choose a niche</Button>
      </div>
    );
  return status.data?.niche?.id === activeNiche ? children : <Loading />;
}

export function NicheSwitcher() {
  const list = useData<Summary[]>(directory);
  const niche = useStatus().data!.niche;
  const [creating, create] = useState(false);
  const [saving, setSaving] = useState(false);
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            className="niche-switch"
            variant="outline"
            aria-label={"Switch niche, " + niche.name}
          >
            <Layers3 />
            <span>{niche.name}</span>
            <ChevronsUpDown />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="niche-menu">
          {list.data
            ?.filter((n) => !n.archived)
            .map((n) => (
              <DropdownMenuItem
                key={n.id}
                onSelect={() => n.id !== activeNiche && enter(n.id)}
              >
                {n.name}
                {activeNiche === n.id && <Check />}
              </DropdownMenuItem>
            ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => create(true)}>
            <Plus />
            New niche
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to="/settings/niche">
              <Settings2 />
              Manage niche
            </Link>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {creating && (
        <Modal title="Create a niche" busy={saving} close={() => create(false)}>
          <ProfileForm onBusy={setSaving} cancel={() => create(false)} />
        </Modal>
      )}
    </>
  );
}

function ProfileForm({
  niche,
  onBusy,
  cancel,
}: {
  niche?: Niche;
  onBusy?: (busy: boolean) => void;
  cancel?: () => void;
}) {
  const [version, setVersion] = useState(niche?.version);
  const [profile, set] = useState(() => ({
    name: niche?.name || "",
    category: "",
    topics: "",
    audience: "",
    instructions: "",
    language: "auto",
    objective: "Balanced",
    ...niche?.profile,
  }));
  const [busy, save] = useState(false);
  const [error, fail] = useState("");
  const preset = Object.hasOwn(categories, profile.category)
    ? profile.category
    : profile.category
      ? "Custom"
      : "";
  const [custom, chooseCustom] = useState(preset === "Custom");
  function field(key: keyof typeof profile) {
    return {
      value: profile[key],
      onChange: (e: { target: { value: string } }) =>
        set({ ...profile, [key]: e.target.value }),
    };
  }
  return (
    <form
      className="niche-stack"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!profile.category.trim() || !profile.name.trim()) {
          fail("Choose a category and give this niche a name.");
          return;
        }
        save(true);
        onBusy?.(true);
        fail("");
        try {
          const {
            name,
            category,
            topics,
            audience,
            instructions,
            language,
            objective,
          } = profile;
          const result = await send<Summary>(
            niche ? "/niches/" + niche.id + "?version=" + version : directory,
            {
              name,
              category,
              topics,
              audience,
              instructions,
              language,
              objective,
            },
            niche ? "put" : "post",
          );
          setVersion(result.version);
          if (!niche) enter(result.id, "/settings/niche");
          else
            notify("Niche saved. Your next clips will use these preferences.");
        } catch (error) {
          fail((error as Error).message);
        } finally {
          save(false);
          onBusy?.(false);
        }
      }}
    >
      <label>
        Niche name
        <Input
          required
          maxLength={56}
          placeholder="For example, Weekend gaming"
          {...field("name")}
        />
      </label>
      <div>
        What do you create?
        <ToggleGroup
          className="niche-categories"
          type="single"
          spacing={2}
          aria-label="Category"
          value={custom ? "Custom" : preset}
          onValueChange={(value) => {
            if (value) {
              chooseCustom(value === "Custom");
              set({ ...profile, category: value === "Custom" ? "" : value });
            }
          }}
        >
          {Object.entries(categories).map(([name, Icon]) => (
            <ToggleGroupItem value={name} key={name}>
              <Icon />
              {name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      {custom && (
        <label>
          Custom category
          <Input
            required
            maxLength={50}
            placeholder="For example, Travel"
            {...field("category")}
          />
        </label>
      )}
      <Disclosure title={<>Audience and clipping preferences</>}>
        <div className="niche-stack">
          <label>
            Audience
            <Input
              maxLength={150}
              placeholder="Who are you creating for?"
              {...field("audience")}
            />
          </label>
          <label>
            Topics to favor
            <Input
              maxLength={200}
              placeholder="For example, speedruns, boss battles"
              {...field("topics")}
            />
          </label>
          <div className="niche-pair">
            <Select
              label="Editorial goal"
              items={["Balanced", "Action", "Story", "Education", "Comedy"]}
              value={profile.objective}
              onChange={(objective) => set({ ...profile, objective })}
            />
            <Select
              label="Spoken language"
              items={[
                ["auto", "Auto-detect"],
                ["en", "English"],
                ["hi", "Hindi / Hinglish"],
              ]}
              value={profile.language}
              onChange={(language) => set({ ...profile, language })}
            />
          </div>
          <label>
            Local model instructions
            <Textarea
              placeholder="What should the editor emphasize?"
              maxLength={500}
              {...field("instructions")}
            />
          </label>
          <p className="hint">
            Project defaults and individual clip settings take priority.
            Changing category starts fresh learning.
          </p>
        </div>
      </Disclosure>
      {error && <Problem message={error} />}
      {niche && version && niche.version > version && (
        <Problem
          message="Your saved profile changed. Reload to use the latest version."
          retry={() => {
            set({ ...niche.profile, name: niche.name });
            setVersion(niche.version);
            chooseCustom(!Object.hasOwn(categories, niche.profile.category));
            fail("");
          }}
        />
      )}
      <div className="row">
        {cancel && (
          <Button
            disabled={busy}
            type="button"
            variant="ghost"
            onClick={cancel}
          >
            Cancel
          </Button>
        )}
        <Button type="submit" disabled={busy}>
          {busy ? "Saving…" : niche ? "Save changes" : "Create niche"}
          {!niche && <ArrowRight />}
        </Button>
      </div>
    </form>
  );
}

export function NicheSettings({ niche }: { niche: Niche }) {
  const list = useData<Summary[]>(directory);
  const [inbox, show] = useState(false);
  return (
    <>
      <div className="niche-layout">
        <section className="panel">
          <h2>Editorial profile</h2>
          <ProfileForm niche={niche} />
        </section>
        <div className="niche-stack">
          <section className="panel niche-stack">
            <h2>Start in {niche.name}</h2>
            <p>
              Make clips right away. Connect one account per platform when
              you’re ready to publish.
            </p>
            <Button asChild>
              <Link to="/">
                Create clips <ArrowRight />
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/settings/connectors">Manage accounts</Link>
            </Button>
          </section>
          <section className="panel niche-stack">
            <h2 className="row">
              <Inbox />
              Unassigned items
            </h2>
            <p>
              Review older projects and accounts before assigning them to this
              niche.
            </p>
            <Button variant="outline" onClick={() => show(true)}>
              Review inbox
            </Button>
          </section>
          <section className="panel niche-stack">
            <h2>Manage niche</h2>
            <Lifecycle action="reset" niche={niche} />
            <Lifecycle action="archive" niche={niche} />
            <Archives list={list.data || []} />
          </section>
        </div>
      </div>
      {inbox && <Assignment niche={niche} close={() => show(false)} />}
    </>
  );
}

function Archives({ list }: { list: Summary[] }) {
  const archived = list.filter((n) => n.archived);
  return archived.length ? (
    <Disclosure
      title={
        <>
          <Archive /> Archived niches ({archived.length})
        </>
      }
    >
      {archived.map((n) => (
        <div className="row" key={n.id}>
          {n.name}
          <Lifecycle action="restore" niche={n} />
          <Lifecycle action="delete" niche={n} />
        </div>
      ))}
    </Disclosure>
  ) : null;
}
const actions = {
  archive: [
    "Archive niche",
    "Hide this niche and keep its content and connections. You can restore it later.",
  ],
  reset: [
    "Reset learning",
    "Stop using past review decisions for future suggestions. Clips and decisions stay saved.",
  ],
  restore: [
    "Restore",
    "Bring this niche back with its content and connections.",
  ],
  delete: [
    "Delete",
    "Permanently remove this empty niche. Only empty archived niches can be deleted.",
  ],
};
function Lifecycle({
  niche,
  action,
}: {
  niche: Summary | Niche;
  action: keyof typeof actions;
}) {
  const [open, show] = useState(false);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [label, text] = actions[action];
  return (
    <>
      <Button
        variant="outline"
        onClick={() => {
          fail("");
          show(true);
        }}
      >
        {label}
      </Button>
      {open && (
        <Modal
          title={label + " · " + niche.name}
          close={() => show(false)}
          busy={busy}
        >
          <p>{text}</p>
          {error && <Problem message={error} />}
          <Button
            disabled={busy}
            onClick={async () => {
              wait(true);
              try {
                await send("/niches/" + niche.id + "/state?action=" + action);
                if (action === "archive") enter("");
                if (action === "restore") enter(niche.id);
                show(false);
              } catch (error) {
                fail((error as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            {busy ? "Working…" : label}
          </Button>
        </Modal>
      )}
    </>
  );
}

type InboxData = {
  projects: { id: string; titles: string[] }[];
  accounts: {
    id: string;
    name: string;
    platform: string;
    externalId: string;
  }[];
  library: boolean;
};
function Assignment({ niche, close }: { niche: Niche; close: () => void }) {
  const data = useData<InboxData>("/niches/inbox");
  const [selected, select] = useState<string[]>([]);
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const inbox = data.data;
  const stale = selected.some((key) =>
    key === "library"
      ? !inbox?.library
      : ![...(inbox?.accounts || []), ...(inbox?.projects || [])].some(
          (item) => item.id === key,
        ),
  );
  function option(key: string, label: string, platform?: string) {
    return (
      <label className="niche-option" key={key}>
        <Switch
          disabled={
            busy ||
            (!!platform &&
              inbox?.accounts.some(
                (a) =>
                  a.platform === platform &&
                  a.id !== key &&
                  selected.includes(a.id),
              ))
          }
          checked={selected.includes(key)}
          onCheckedChange={(checked) =>
            select((old) =>
              checked ? [...old, key] : old.filter((k) => k !== key),
            )
          }
        />
        {label}
      </label>
    );
  }
  return (
    <Modal title={"Assign to " + niche.name} close={close} busy={busy}>
      {data.error ? (
        <Problem message={data.error.message} retry={data.refetch} />
      ) : !inbox ? (
        <Loading />
      ) : !inbox.accounts.length && !inbox.projects.length && !inbox.library ? (
        <p>All items have been assigned.</p>
      ) : (
        <div className="niche-stack">
          <p>
            Only select items that belong together. Projects sharing a recording
            move together. This assignment is permanent.
          </p>
          {!!inbox.accounts.length && (
            <div>
              <h3>Publishing accounts</h3>
              {inbox.accounts.map((a) =>
                option(
                  a.id,
                  a.platform +
                    " · " +
                    a.name +
                    (a.platform === "youtube" ? " · " + a.externalId : ""),
                  a.platform,
                ),
              )}
            </div>
          )}
          {!!inbox.projects.length && (
            <div>
              <h3>Project groups</h3>
              {inbox.projects.map((g) => option(g.id, g.titles.join(" · ")))}
            </div>
          )}
          {inbox.library &&
            option(
              "library",
              "Other saved sources, creators, templates and defaults",
            )}
          {stale && (
            <Problem message="The inbox changed. Close and reopen it to review your selection." />
          )}
          {error && <Problem message={error} />}
          <Button
            disabled={busy || stale || !selected.length}
            onClick={async () => {
              wait(true);
              fail("");
              try {
                const ids = (items: { id: string }[]) =>
                  items
                    .map((item) => item.id)
                    .filter((id) => selected.includes(id));
                await send("/niches/" + niche.id + "/assign", {
                  accounts: ids(inbox.accounts),
                  projects: ids(inbox.projects),
                  library: selected.includes("library"),
                });
                notify("Assigned to " + niche.name);
                close();
              } catch (error) {
                fail((error as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            {busy ? "Assigning…" : "Assign to " + niche.name}
          </Button>
        </div>
      )}
    </Modal>
  );
}
