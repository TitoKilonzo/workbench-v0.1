"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ContactMessage, errorText, timeAgo } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function Inbox() {
  const { user } = useSession();
  const [rows, setRows] = useState<ContactMessage[]>([]);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api<ContactMessage[]>("/admin/messages").then(setRows).catch((e) => setError(errorText(e)));
  }, []);
  useEffect(() => { if (user?.is_admin) load(); }, [user, load]);

  if (!user?.is_admin) {
    return <div className="panel empty"><h2>Administrators only</h2>
      <p>Ask an administrator to run the make-admin command for your account.</p></div>;
  }
  return (
    <div className="stack">
      <div className="page-title"><div><h1>Contact inbox</h1>
        <p>Messages sent from the public contact form.</p></div></div>
      {error && <p className="error" role="alert">{error}</p>}
      {rows.length === 0 && <div className="panel empty"><h2>No messages</h2>
        <p>New messages from the contact page appear here.</p></div>}
      {rows.map((m) => (
        <article key={m.id} className="panel stack">
          <div className="row between">
            <b>{m.name}{m.organisation ? `, ${m.organisation}` : ""}</b>
            <span className="muted">{timeAgo(m.created_at)}</span>
          </div>
          <div className="row"><a href={`mailto:${m.email}`}>{m.email}</a><span className="tag">{m.topic}</span></div>
          <p className="comment">{m.message}</p>
          <div><button onClick={() => {
            api(`/admin/messages/${m.id}`, "DELETE").then(load).catch((e) => setError(errorText(e)));
          }}>Delete</button></div>
        </article>
      ))}
    </div>
  );
}
