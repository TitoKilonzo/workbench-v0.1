"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, errorText, Project, User } from "@/lib/api";
import Workspace from "@/components/Workspace";

function SignIn({ onSignedIn }: { onSignedIn: (user: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  return (
    <main className="signin">
      <h1>Analytics Workbench</h1>
      <form className="panel stack" onSubmit={(e) => {
        e.preventDefault();
        setError("");
        api<User>(`/auth/${creating ? "register" : "login"}`, "POST", { email, password })
          .then(onSignedIn).catch((err) => setError(errorText(err)));
      }}>
        <label>Email<input type="email" required value={email} autoComplete="email"
          onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password (at least 10 characters)
          <input type="password" required minLength={10} value={password}
            autoComplete={creating ? "new-password" : "current-password"}
            onChange={(e) => setPassword(e.target.value)} /></label>
        <button className="button-primary" type="submit">
          {creating ? "Create account" : "Sign in"}
        </button>
        <button type="button" onClick={() => setCreating(!creating)}>
          {creating ? "I already have an account" : "Create an account"}
        </button>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </main>
  );
}

export default function Home() {
  const [user, setUser] = useState<User | null>();
  const [projects, setProjects] = useState<Project[]>([]);
  const [active, setActive] = useState<Project>();
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<User>("/auth/me").then(setUser).catch((e) => {
      setUser(null);
      if (!(e instanceof ApiError && e.status === 401)) setError(errorText(e));
    });
  }, []);

  const load = useCallback(() => {
    api<Project[]>("/projects?size=200").then(setProjects).catch((e) => setError(errorText(e)));
  }, []);
  useEffect(() => { if (user) load(); }, [user, load]);

  if (user === undefined) return <main className="signin">Loading...</main>;
  if (user === null) return <SignIn onSignedIn={setUser} />;

  return (
    <div className="shell">
      <aside className="sidebar stack">
        <h1>Workbench</h1>
        <form className="stack" onSubmit={(e) => {
          e.preventDefault();
          api<Project>("/projects", "POST", { name })
            .then((p) => { setName(""); setActive(p); load(); })
            .catch((err) => setError(errorText(err)));
        }}>
          <input required value={name} placeholder="New project name" aria-label="Project name"
            onChange={(e) => setName(e.target.value)} />
          <button className="button-primary" type="submit">Create project</button>
        </form>
        <nav className="stack tight" aria-label="Projects">
          {projects.map((p) => (
            <button key={p.id} className="project" onClick={() => setActive(p)}
              aria-current={p.id === active?.id ? "page" : undefined}>{p.name}</button>
          ))}
        </nav>
        <p>{user.email}</p>
        <button onClick={() => {
          api("/auth/logout", "POST").then(() => {
            setUser(null);
            setActive(undefined);
            setProjects([]);
          }).catch((e) => setError(errorText(e)));
        }}>Sign out</button>
      </aside>
      <main className="content">
        {error && <p className="panel error">{error}</p>}
        {active ? <Workspace key={active.id} project={active} />
          : <p>Create or select a project.</p>}
      </main>
    </div>
  );
}
