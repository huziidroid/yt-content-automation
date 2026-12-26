import { activeNiche } from "@studio/utils";
import axios from "axios";
export const http = axios.create({ baseURL: "/api/v1" });
http.interceptors.request.use((config) => {
  if (
    activeNiche &&
    (!config.url?.startsWith("/niches") ||
      config.url.startsWith("/niches/" + activeNiche + "/") ||
      config.url.startsWith("/niches/" + activeNiche + "?"))
  )
    config.headers.set("X-Studio-Niche", activeNiche);
  return config;
});
http.interceptors.response.use(
  (r) => r,
  (error) => {
    const detail = error.response?.data?.detail;
    const status = error.response?.status;
    let message = typeof detail === "string" ? detail : detail?.[0]?.msg;
    if (!status)
      message =
        "Can’t reach Reel Studio. Check that the local API is running and try again.";
    else if (status === 503 && error.config?.url?.startsWith("/explore?"))
      message =
        "The video source is unavailable. Check your connection and try again.";
    else if (status >= 500)
      message =
        "The local service couldn’t finish this request. Retry once, then check the processing queue.";
    else if (status === 413)
      message = "This file is too large. Choose a smaller recording.";
    else if (status === 429)
      message =
        "The service has reached its request limit. Wait a few minutes and retry.";
    throw Object.assign(
      new Error(
        message ||
          "Couldn’t save this change. Review the fields and try again.",
      ),
      { status },
    );
  },
);
