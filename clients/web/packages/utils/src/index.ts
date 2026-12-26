export const clock = (t: number, ms = false) =>
  [
    ...(t >= 3600 ? [Math.floor(t / 3600)] : []),
    Math.floor(t / 60) % 60,
    Math.floor(t) % 60,
  ]
    .map((n) => String(n).padStart(2, "0"))
    .join(":") +
  (ms ? "." + String(Math.floor(t * 1000) % 1000).padStart(3, "0") : "");
export const date = (t: string) =>
  new Date(t).toLocaleDateString("en", { month: "short", day: "numeric" });
// Pin an immutable owner to this document, including all pending callbacks.
export const activeNiche = sessionStorage.getItem("studio.niche") || "";
export const scopeQuery = "?niche=" + encodeURIComponent(activeNiche);
export const media = (file?: string) =>
  file ? "/media/" + file + scopeQuery : undefined;
export const active = (s: string) => ["queued", "running"].includes(s);
export const gb = (n: number) => (n / 1024 ** 3).toFixed(1) + " GB";
