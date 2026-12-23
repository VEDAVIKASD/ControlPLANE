import { useEffect, useState } from "react";
export type Workspace = {
  id: string;
  name: string;
  organization: string;
  organization_id: string;
  role: "owner" | "admin" | "developer" | "viewer";
};
export const base = "/api/platform";
export async function api<T = void>(
  path: string,
  method = "GET",
  body?: object,
  workspace?: string,
  key?: string,
): Promise<T> {
  const generation = path === "/v1/chat/completions";
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(generation ? 50000 : 20000),
      headers: {
        ...(method !== "GET" && {
          "Content-Type": "application/json",
          "X-ControlPlane-CSRF": "1",
        }),
        ...(workspace && {
          [generation ? "X-ControlPlane-Tenant" : "X-ControlPlane-Workspace"]:
            workspace,
        }),
        ...(key && { Authorization: "Bearer " + key }),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw Error(
      "Connection interrupted. Check the current state before retrying.",
    );
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (
    res.status === 401 &&
    !generation &&
    location.pathname.startsWith("/console")
  )
    location.replace(
      "/login?" + (sessionStorage.space ? "expired=1&" : "") + "next=" +
        encodeURIComponent(location.pathname + location.search),
    );
  // Never relay backend tracebacks, connection details or hosting errors.
  if (res.status >= 500 && !generation) {
    if (res.status === 503 && data?.code === "preview_database_unconfigured")
      throw Error(
        "This Preview needs a database connection. Contact your administrator to finish setup.",
      );
    if (
      res.status === 503 &&
      data?.detail === "Developer platform is unavailable."
    )
      throw Error(
        "Account access is disabled for this deployment. Contact your administrator.",
      );
    throw Error(
      "The workspace service is temporarily unavailable. Check your connection and try again. If this continues, contact your administrator.",
    );
  }
  if (generation && data?.controlplane?.decision === "ERROR") return data;
  if (!res.ok || data === null)
    throw Error(
      typeof data?.detail === "string" && res.status < 500
        ? data.detail
        : "Request failed (" +
            res.status +
            "). Check your inputs or try again later.",
    );
  return data;
}
export function useLoad<T>(url: string, workspace?: string) {
  const [version, bump] = useState(0),
    [result, set] = useState<{ id: string; data?: T; error?: string }>();
  const id = JSON.stringify([url, workspace, version]);
  useEffect(() => {
    let active = true;
    if (url)
      api<T>(url, "GET", undefined, workspace)
        .then((data) => {
          if (active) set({ id, data });
        })
        .catch((e) => {
          if (active) set({ id, error: e.message });
        });
    return () => {
      active = false;
    };
  }, [id, url, workspace]);
  return {
    ...(result?.id === id ? result : {}),
    reload: () => bump((n) => n + 1),
  };
}
