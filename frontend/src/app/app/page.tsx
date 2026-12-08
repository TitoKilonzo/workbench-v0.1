"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { api, errorText, Project } from "@/lib/api";

export default function Projects() {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Project[]>("/projects?size=200").then(setProjects).catch((e) => setError(errorText(e)));
  }, []);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("name") ?? "");
    try {
      const p = await api<Project>("/projects", "POST", { name });
      router.push(`/app/${p.id}/datasets`);
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <div className="stack">
      <div className="page-title">
        <div><h1>Projects</h1><p>Each project holds its own datasets, pipelines, models and team.</p></div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="panel row" onSubmit={create}>
        <label style={{ flex: "1 1 260px" }}>New project name<input name="name" required maxLength={120} /></label>
        <button className="button-primary" type="submit" style={{ alignSelf: "end" }}>Create project</button>
      </form>
      {projects?.length === 0 && (
        <div className="panel empty">
          <h2>No projects yet</h2>
          <p>Create a project above, then upload a dataset to profile and clean it.</p>
        </div>
      )}
      <div className="cols-3">
        {projects?.map((p) => (
          <Link key={p.id} className="project-card" href={`/app/${p.id}`}>
            <h3>{p.name}</h3><span className="tag">{p.role}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
