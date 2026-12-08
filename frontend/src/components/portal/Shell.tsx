"use client";

import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import Icon, { IconName } from "../Icon";
import Logo from "../Logo";
import { api, Project } from "@/lib/api";
import { GROUPS, sectionFor } from "@/lib/nav";
import { useSession } from "@/lib/session";

interface Command { id: string; label: string; hint: string; icon: IconName; href: string }

function Palette({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [index, setIndex] = useState(0);
  const found = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return commands.filter((c) => !needle || `${c.label} ${c.hint}`.toLowerCase().includes(needle));
  }, [commands, q]);
  const go = (c?: Command) => { if (c) { onClose(); router.push(c.href); } };

  return (
    <div className="palette-back" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="palette" role="dialog" aria-modal="true" aria-label="Go to">
        <input autoFocus placeholder="Go to a page or project" value={q} aria-label="Search"
          onChange={(e) => { setQ(e.target.value); setIndex(0); }}
          onKeyDown={(e) => {
            if (e.key === "Escape") onClose();
            else if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, found.length - 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
            else if (e.key === "Enter") go(found[index]);
          }} />
        <ul role="listbox">
          {found.map((c, i) => (
            <li key={c.id} role="option" aria-selected={i === index}>
              <button onClick={() => go(c)} onMouseEnter={() => setIndex(i)}>
                <Icon name={c.icon} />{c.label}<small>{c.hint}</small>
              </button>
            </li>
          ))}
          {found.length === 0 && <li className="muted" style={{ padding: 12 }}>Nothing matches.</li>}
        </ul>
      </div>
    </div>
  );
}

export default function Shell({ children }: { children: ReactNode }) {
  const { user, signOut } = useSession();
  const router = useRouter();
  const path = usePathname();
  const params = useParams<{ projectId?: string; tab?: string }>();
  const projectId = params.projectId;
  const [projects, setProjects] = useState<Project[]>([]);
  const [open, setOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const last = useRef(path);

  useEffect(() => { api<Project[]>("/projects?size=200").then(setProjects).catch(() => setProjects([])); }, [projectId, path === "/app"]);
  useEffect(() => { if (last.current !== path) { last.current = path; setOpen(false); } }, [path]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((p) => !p); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const project = projects.find((p) => p.id === projectId);
  const commands = useMemo<Command[]>(() => [
    { id: "projects", label: "All projects", hint: "Portal", icon: "home", href: "/app" },
    ...(user?.is_admin ? [{ id: "inbox", label: "Contact inbox", hint: "Admin", icon: "mail" as IconName, href: "/app/inbox" }] : []),
    ...(projectId ? [{ id: "overview", label: "Project overview", hint: project?.name ?? "Project", icon: "home" as IconName, href: `/app/${projectId}` }] : []),
    ...(projectId ? GROUPS.flatMap((g) => g.items.map((s) => ({
      id: s.slug, label: s.label, hint: s.blurb, icon: s.icon, href: `/app/${projectId}/${s.slug}` }))) : []),
    ...projects.filter((p) => p.id !== projectId).map((p) => ({
      id: p.id, label: p.name, hint: "Open project", icon: "database" as IconName, href: `/app/${p.id}` })),
  ], [projects, projectId, project, user]);

  const here = params.tab ? sectionFor(params.tab)?.label : undefined;

  return (
    <div className="shell" data-open={open}>
      <aside className="sidebar on-cobalt" aria-label="Portal">
        <Logo href="/app" />
        {projectId && (
          <label style={{ color: "#a9c2ec", fontWeight: 500, fontSize: ".85rem" }}>Project
            <select value={projectId} onChange={(e) => router.push(`/app/${e.target.value}`)}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
        )}
        <nav aria-label="Portal sections" className="stack">
          <div className="side-group">
            <Link className="side-link" href="/app" aria-current={path === "/app" ? "page" : undefined}>
              <Icon name="home" />Projects</Link>
            {projectId && (
              <Link className="side-link" href={`/app/${projectId}`}
                aria-current={path === `/app/${projectId}` ? "page" : undefined}>
                <Icon name="grid" />Overview</Link>
            )}
            {user?.is_admin && (
              <Link className="side-link" href="/app/inbox" aria-current={path === "/app/inbox" ? "page" : undefined}>
                <Icon name="mail" />Contact inbox</Link>
            )}
          </div>
          {projectId && GROUPS.map((g) => (
            <div className="side-group" key={g.title}>
              <h2>{g.title}</h2>
              {g.items.map((s) => (
                <Link key={s.slug} className="side-link" href={`/app/${projectId}/${s.slug}`}
                  aria-current={params.tab === s.slug ? "page" : undefined}>
                  <Icon name={s.icon} />{s.label}</Link>
              ))}
            </div>
          ))}
        </nav>
        <div className="side-foot">
          <span style={{ overflowWrap: "anywhere" }}>{user?.email}</span>
          <button onClick={() => { void signOut().then(() => router.push("/")); }}>
            <Icon name="logout" size={16} />Sign out</button>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="sidebar-toggle" aria-label="Menu" aria-expanded={open}
            onClick={() => setOpen(!open)}><Icon name="menu" /></button>
          <nav className="crumbs" aria-label="Breadcrumb">
            <Link href="/app">Projects</Link>
            {project && <><Icon name="chevron" size={14} />
              {here ? <Link href={`/app/${project.id}`}>{project.name}</Link> : <b>{project.name}</b>}</>}
            {here && <><Icon name="chevron" size={14} /><b>{here}</b></>}
          </nav>
          <button className="kbd-btn" onClick={() => setPalette(true)} aria-label="Go to">
            <Icon name="search" size={16} /><span>Go to</span><kbd>Ctrl K</kbd>
          </button>
        </header>
        <main id="main" className="content">{children}</main>
      </div>
      {palette && <Palette commands={commands} onClose={() => setPalette(false)} />}
    </div>
  );
}
