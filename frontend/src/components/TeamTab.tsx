"use client";

import { useCallback, useEffect, useState } from "react";
import { api, errorText, Project, Version } from "@/lib/api";

interface Comment {
  id: string; body: string; email: string; version_id: string | null;
  created_at: string; mine: boolean;
}
interface Member { email: string; role: string }

export default function TeamTab({ project, version, datasets }: {
  project: Project; version?: Version; datasets: Version[];
}) {
  const [members, setMembers] = useState<Member[]>([]);
  const [comments, setComments] = useState<Comment[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("viewer");
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const owner = project.role === "owner";

  const load = useCallback(() => {
    Promise.all([
      api<Member[]>(`/projects/${project.id}/members`).then(setMembers),
      api<Comment[]>(`/projects/${project.id}/comments`).then(setComments),
    ]).catch((e) => setError(errorText(e)));
  }, [project.id]);
  useEffect(load, [load]);

  const change = (action: Promise<unknown>, then?: () => void) => {
    setError("");
    action.then(() => { then?.(); load(); }).catch((e) => setError(errorText(e)));
  };
  const label = (id: string | null) => {
    const found = datasets.find((d) => d.id === id);
    return found ? ` on ${found.name} v${found.number}` : "";
  };

  return (
    <div className="split">
      <aside className="stack">
        <h3>Members</h3>
        <ul className="list">
          {members.map((m) => (
            <li className="row between" key={m.email}>
              <span>{m.email}: {m.role}</span>
              {owner && <button onClick={() => change(api(
                `/projects/${project.id}/members/${encodeURIComponent(m.email)}`, "DELETE"))}>
                Remove
              </button>}
            </li>
          ))}
        </ul>
        {owner && (
          <form className="stack" onSubmit={(e) => {
            e.preventDefault();
            change(api(`/projects/${project.id}/members`, "PUT", { email, role }),
              () => setEmail(""));
          }}>
            <input type="email" required placeholder="Email of an existing account"
              aria-label="Member email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <select value={role} aria-label="Role" onChange={(e) => setRole(e.target.value)}>
              <option>viewer</option><option>editor</option><option>owner</option>
            </select>
            <button type="submit">Set role</button>
          </form>
        )}
      </aside>
      <section className="stack">
        <h3>Comments</h3>
        <form className="stack" onSubmit={(e) => {
          e.preventDefault();
          change(api(`/projects/${project.id}/comments`, "POST",
            { body, version_id: version?.id ?? null }), () => setBody(""));
        }}>
          <label>
            New comment{version ? ` on ${version.name} v${version.number}` : ""}
            <textarea required rows={3} maxLength={4000} value={body}
              onChange={(e) => setBody(e.target.value)} />
          </label>
          <div><button className="button-primary" type="submit">Post</button></div>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        {comments.map((c) => (
          <article className="card stack tight" key={c.id}>
            <p className="muted">
              {c.email}{label(c.version_id)}, {new Date(c.created_at).toLocaleString()}
            </p>
            <p className="comment">{c.body}</p>
            {(c.mine || owner) && (
              <div><button onClick={() => change(api(`/comments/${c.id}`, "DELETE"))}>
                Delete
              </button></div>
            )}
          </article>
        ))}
      </section>
    </div>
  );
}
