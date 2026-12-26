import { Badge } from "@studio/ui/shadcn/badge";
import {
  CheckCircle2,
  CircleAlert,
  Clock3,
  LoaderCircle,
  Ban,
  CalendarClock,
} from "lucide-react";

const states = {
  done: { label: "Completed", icon: CheckCircle2 },
  scheduled: { label: "Scheduled", icon: CalendarClock },
  queued: { label: "Queued", icon: Clock3 },
  running: { label: "Running", icon: LoaderCircle },
  failed: { label: "Failed", icon: CircleAlert },
  cancelled: { label: "Cancelled", icon: Ban },
};

export function JobStatus({ state, label }: { state: string; label?: string }) {
  const status = states[state as keyof typeof states];
  const Icon = status?.icon ?? Clock3;
  return (
    <Badge variant="outline" className={"job-status " + state}>
      <Icon className={state === "running" ? "spin" : undefined} />
      {label || status?.label || state}
    </Badge>
  );
}

const dateFormat = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
export function JobTime({ date }: { date: string }) {
  const when = new Date(date);
  return (
    <time dateTime={date} title={when.toLocaleString()}>
      {dateFormat.format(when)}
    </time>
  );
}

export function WorkerStatus({ online }: { online: boolean }) {
  return (
    <span
      className={"worker-status" + (online ? "" : " offline")}
      role="status"
    >
      {online ? "Worker online" : "Worker offline"}
    </span>
  );
}
