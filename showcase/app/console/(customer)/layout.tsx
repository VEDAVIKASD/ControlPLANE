"use client";
import { useEffect, useState, ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Layers,
  LayoutDashboard,
  Activity,
  ShieldCheck,
  FileCheck,
  Inbox,
  KeyRound,
  Plug,
  Terminal,
  BookOpen,
  ChartColumn,
  Users,
  Settings,
  Menu,
  Moon,
  Sun,
  LogOut,
  PanelLeft,
} from "lucide-react";
import { api, base, useLoad, Workspace } from "@/customer/client";
import { Context, Modal, Wait, useAction } from "@/customer/ui";
import "@/customer/theme.css";
const links = [
  ["Governance", "Overview", "", LayoutDashboard],
  ["", "Request explorer", "events", Activity],
  ["", "Policies", "policies", ShieldCheck],
  ["", "Audit receipts", "receipts", FileCheck],
  ["", "Human review", "reviews", Inbox],
  ["Developers", "API keys", "api-keys", KeyRound],
  ["", "Integrations", "integrations", Plug],
  ["", "Playground", "playground", Terminal],
  ["", "API reference", "api-reference", BookOpen],
  ["Settings", "Usage", "usage", ChartColumn],
  ["", "Team access", "team", Users],
  ["", "Settings", "settings", Settings],
] as const;
export default function Layout({ children }: { children: ReactNode }) {
  const pathname = usePathname(),
    section = pathname.split("/")[2] || "",
    title = links.find((x) => x[2] === section)?.[1] || "Receipt";
  const [dark, D] = useState(false),
    [mini, M] = useState(false),
    [open, O] = useState(false),
    [selected, S] = useState<string>();
  const user = useLoad<{ email: string }>(base + "/me"),
    spaces = useLoad<Workspace[]>(user.data ? base + "/workspaces" : ""),
    a = useAction();
  useEffect(() => {
    D(localStorage.theme === "dark");
    S(
      new URLSearchParams(location.search).get("workspace") ||
        sessionStorage.space ||
        "",
    );
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) location.reload();
    };
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);
  useEffect(() => {
    O(false);
    document.getElementById("page-title")?.focus();
  }, [pathname]);
  const ws = spaces.data?.find((w) => w.id === selected) || spaces.data?.[0];
  useEffect(() => {
    if (ws) sessionStorage.space = ws.id;
  }, [ws]);
  function switchTo(id: string) {
    sessionStorage.space = id;
    location.replace("/console");
  }
  const nav = (
    <nav aria-label="Workspace">
      <b className="brand">
        <Layers /> <span>ControlPlane</span>
      </b>
      {links.map(([group, label, path, Icon]) => (
        <div key={label}>
          {group && <small>{group}</small>}
          <Link
            onClick={() => O(false)}
            title={label}
            aria-label={label}
            aria-current={section === path ? "page" : undefined}
            href={path ? "/console/" + path : "/console"}
          >
            <Icon size={17} />
            <span>{label}</span>
          </Link>
        </div>
      ))}
    </nav>
  );
  return (
    <div className={"cp " + (dark ? "dark " : "") + (mini ? "mini" : "")}>
      {!user.data || !spaces.data || selected === undefined ? (
        <Wait {...(user.data ? spaces : user)} />
      ) : (
        <>
          <aside>
            {nav}
            <div className="account">
              <b className="avatar">{user.data.email[0].toUpperCase()}</b>
              <div>
                <strong>{ws?.name}</strong>
                <p>{user.data.email}</p>
              </div>
            </div>
          </aside>
          {open && (
            <Modal title="Navigation" close={() => O(false)}>
              {nav}
            </Modal>
          )}
          <div className="work">
            <header>
              <button
                aria-label="Open navigation"
                className="mobile"
                onClick={() => O(true)}
              >
                <Menu />
              </button>
              <button
                title="Toggle sidebar"
                aria-label="Toggle sidebar"
                className="desktop"
                onClick={() => M(!mini)}
              >
                <PanelLeft />
              </button>
              {ws && (
                <select
                  aria-label="Active workspace"
                  value={ws.id}
                  onChange={(e) => switchTo(e.target.value)}
                >
                  {spaces.data.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.organization === w.name
                        ? w.name
                        : w.organization + " / " + w.name}
                    </option>
                  ))}
                </select>
              )}
              <span className="crumb">
                {" "}
                / <span>{title}</span>
              </span>
              <span className="spacer" />
              <button
                title="Toggle theme"
                aria-label="Toggle theme"
                onClick={() => {
                  localStorage.theme = dark ? "light" : "dark";
                  D(!dark);
                }}
              >
                {dark ? <Sun /> : <Moon />}
              </button>
              <button
                aria-label="Sign out"
                title="Sign out"
                onClick={() =>
                  a.run(async () => {
                    await api(base + "/logout", "POST");
                    sessionStorage.removeItem("space");
                    location.replace("/login");
                  })
                }
              >
                <LogOut />
              </button>
            </header>
            <main>
              {process.env.NEXT_PUBLIC_LOCAL_REHEARSAL === "1" && <p role="note">Synthetic workspace · Simulated activity, usage and latency · Local signatures only · Never enter real credentials</p>}
              {a.feedback}
              <div className="row">
                <h1 id="page-title" tabIndex={-1}>
                  {title}
                </h1>
                <span className="badge">{ws?.role}</span>
              </div>
              {ws ? (
                <Context.Provider
                  key={ws.id}
                  value={{
                    ws,
                    list: spaces.data,
                    email: user.data.email,
                    switchTo,
                  }}
                >
                  {children}
                </Context.Provider>
              ) : (
                <p>
                  No active membership. Ask your administrator for workspace
                  access.
                </p>
              )}
            </main>
          </div>
        </>
      )}
    </div>
  );
}
