import {
  Select as Root,
  SelectTrigger,
  SelectContent,
  SelectItem,
  SelectValue,
} from "./shadcn/select";
export function Select({
  label,
  id,
  disabled,
  value,
  items,
  onChange,
}: {
  label: string;
  id?: string;
  disabled?: boolean;
  value: string;
  items: (string | [string, string])[];
  onChange: (value: string) => void;
}) {
  const empty = "__all__";
  return (
    <label>
      {label}
      <Root
        disabled={disabled}
        value={value || empty}
        onValueChange={(v) => onChange(v === empty ? "" : v)}
      >
        <SelectTrigger id={id} aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" sideOffset={5} collisionPadding={8}>
          {items.map((item) => {
            const [v, t] = typeof item === "string" ? [item, item] : item;
            return (
              <SelectItem key={v} value={v || empty}>
                {t}
              </SelectItem>
            );
          })}
        </SelectContent>
      </Root>
    </label>
  );
}
