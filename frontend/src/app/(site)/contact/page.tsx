"use client";

import { FormEvent, useState } from "react";
import { api, errorText } from "@/lib/api";

const TOPICS = [
  ["general", "General question"], ["deployment", "Deployment and security review"],
  ["feature", "Feature request"], ["issue", "Report a problem"],
] as const;

export default function Contact() {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("/contact", "POST", {
        name: f.get("name"), email: f.get("email"), organisation: f.get("organisation") || null,
        topic: f.get("topic"), message: f.get("message"), website: f.get("website") ?? "",
      });
      setSent(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="page-head on-cobalt">
        <div className="wrap">
          <h1>Talk to us</h1>
          <p>Questions about deployment, security reviews or fit for your team. Messages go to the
            administrators of this installation.</p>
        </div>
      </section>
      <section className="section">
        <div className="wrap narrow">
          {sent ? (
            <div className="panel stack" role="status">
              <h2>Message sent</h2>
              <p>Thank you. An administrator will reply to the email address you gave.</p>
            </div>
          ) : (
            <form className="panel stack" onSubmit={submit}>
              <div className="cols-2">
                <label>Name<input name="name" required maxLength={120} autoComplete="name" /></label>
                <label>Work email<input name="email" type="email" required autoComplete="email" /></label>
              </div>
              <div className="cols-2">
                <label>Organisation (optional)<input name="organisation" maxLength={160} autoComplete="organization" /></label>
                <label>Topic
                  <select name="topic" defaultValue="general">
                    {TOPICS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </label>
              </div>
              <label>Message
                <textarea name="message" required minLength={10} maxLength={5000} rows={7} />
              </label>
              <div className="hp" aria-hidden="true">
                <label>Website<input name="website" tabIndex={-1} autoComplete="off" /></label>
              </div>
              <div><button className="button-primary" type="submit" disabled={busy}>
                {busy ? "Sending" : "Send message"}</button></div>
              {error && <p className="error" role="alert">{error}</p>}
            </form>
          )}
        </div>
      </section>
    </>
  );
}
