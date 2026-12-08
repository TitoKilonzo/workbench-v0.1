import type { Metadata } from "next";
import Link from "next/link";
import Icon from "@/components/Icon";

export const metadata: Metadata = { title: "Security" };

const CONTROLS = [
  { t: "Passwords and sessions", d: "Passwords are hashed with Argon2. Sessions use signed, HTTP-only cookies. Sign-in and registration are rate limited." },
  { t: "Roles per project", d: "Viewer, editor and owner roles are checked on the server for every request. Users cannot see projects they are not members of." },
  { t: "Encrypted credentials", d: "Database connection passwords are encrypted with a key that you hold, and are never returned by the API." },
  { t: "Sandboxed SQL", d: "User queries run on an in-memory DuckDB with SELECT only, external file and network access disabled, and a time limit." },
  { t: "Controlled connectors", d: "Database connections are read-only, and loopback, link-local and internal addresses are refused to prevent server-side request forgery." },
  { t: "Aggregates, not raw rows", d: "The browser receives previews and aggregated chart data. Full datasets stay on the server." },
  { t: "Audit log", d: "Uploads, pipeline runs, exports, connection changes and membership changes are recorded with the user and time." },
  { t: "Standard web hardening", d: "Frame blocking, content-type sniffing protection and strict referrer policy on every response, with TLS terminated at the proxy." },
];

export default function Security() {
  return (
    <>
      <section className="page-head on-cobalt">
        <div className="wrap">
          <h1>Security you can inspect</h1>
          <p>The controls below are implemented in the code you deploy. Because you run it on your own
            infrastructure, you decide where data lives and who can reach it.</p>
        </div>
      </section>
      <section className="section">
        <div className="wrap cols-2">
          {CONTROLS.map((c) => (
            <article key={c.t} className="feature">
              <span className="glyph"><Icon name="shield" /></span>
              <h3>{c.t}</h3><p>{c.d}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="section tint">
        <div className="wrap narrow prose">
          <h2>What this does not claim</h2>
          <p className="intro">
            The workbench has not been through a third-party audit or compliance certification, and
            single sign-on and password reset are not built yet. If your organisation requires
            them, <Link href="/contact">tell us</Link> before you plan a rollout.
          </p>
        </div>
      </section>
    </>
  );
}
