import {
  Accordion,
  AccordionItem,
  AccordionTrigger,
  AccordionContent,
} from "./shadcn/accordion";
import { Slider } from "./shadcn/slider";
import { Tooltip, TooltipContent, TooltipTrigger } from "./shadcn/tooltip";
import { CircleAlert, Ellipsis, LoaderCircle } from "lucide-react";
import { useRef, type ReactNode, type ComponentProps } from "react";
import { Button as Control } from "./shadcn/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "./shadcn/dialog";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
} from "./shadcn/dropdown-menu";
import { Alert, AlertDescription } from "./shadcn/alert";
import { Skeleton } from "./shadcn/skeleton";

export function Button({
  $primary,
  ...props
}: ComponentProps<typeof Control> & { $primary?: boolean }) {
  return <Control variant={$primary ? "default" : "outline"} {...props} />;
}
export function Pending({ children }: { children: ReactNode }) {
  return (
    <>
      <LoaderCircle size={16} className="spin" />
      {children}
    </>
  );
}
export function Problem({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <Alert variant="destructive">
      <CircleAlert size={17} />
      <AlertDescription>{message}</AlertDescription>
      {retry && <Button onClick={retry}>Retry</Button>}
    </Alert>
  );
}
export function Actions({
  label,
  items,
}: {
  label: string;
  items: {
    title: string;
    run: () => void;
    danger?: boolean;
    icon?: ReactNode;
  }[];
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger aria-label={label} title={label} className="more">
        <Ellipsis />
      </DropdownMenuTrigger>

      <DropdownMenuContent
        align="end"

        sideOffset={6}
        collisionPadding={8}
      >
        {items.map((item) => (
          <DropdownMenuItem
            variant={item.danger ? "destructive" : "default"}
            key={item.title}
            onSelect={item.run}
          >
            {item.icon}
            {item.title}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
export function Loading({
  message = "Loading workspace…",
}: {
  message?: string;
}) {
  return (
    <div className="empty loading" role="status">
      <Pending>{message}</Pending>
      <Skeleton className="h-1 w-24" />
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function Modal({
  busy = false,
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  busy?: boolean;
}) {
  const opener = useRef(document.activeElement);
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
    >
      <DialogContent
        showCloseButton={!busy}
        aria-busy={busy}
        aria-describedby={undefined}
        onOpenAutoFocus={(event) => {
          const heading = (
            event.currentTarget as HTMLElement
          ).querySelector<HTMLElement>("[data-slot=dialog-title]");
          if (heading) {
            event.preventDefault();
            heading.focus();
          }
        }}
        onCloseAutoFocus={(event) => {
          if (
            opener.current instanceof HTMLElement &&
            opener.current.isConnected
          ) {
            event.preventDefault();
            opener.current.focus();
          }
        }}
      >
        <DialogHeader>
          <DialogTitle tabIndex={-1}>{title}</DialogTitle>
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}
export function Title({
  text,
  sub,
  children,
}: {
  text: string;
  sub?: string;
  children?: ReactNode;
}) {
  return (
    <div className="row spread title">
      <div>
        <h1>{text}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {children}
    </div>
  );
}

export function Disclosure({
  title,
  children,
  className = "",
  open,
  onOpenChange,
  keepMounted = false,
}: {
  title: ReactNode;
  children: ReactNode;
  className?: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  keepMounted?: boolean;
}) {
  const controlled = open === undefined ? {} : { value: open ? "section" : "" };
  return (
    <Accordion
      className={className}
      type="single"
      collapsible
      {...controlled}
      onValueChange={(value) => onOpenChange?.(!!value)}
    >
      <AccordionItem value="section">
        <AccordionTrigger>{title}</AccordionTrigger>
        <AccordionContent forceMount={keepMounted || undefined}>
          {children}
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}

export function Range({
  label,
  value,
  max = 100,
  min = 0,
  step = 1,
  disabled,
  change,
}: {
  label: string;
  value: number;
  max?: number;
  min?: number;
  step?: number;
  disabled?: boolean;
  change: (value: number) => void;
}) {
  return (
    <Slider
      aria-label={label}
      min={min}
      max={max}
      step={step}
      disabled={disabled}
      value={[value]}
      onValueChange={([next]) => change(next)}
    />
  );
}

export function Tip({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}
