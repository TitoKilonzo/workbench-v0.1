"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { api, errorText, User } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const { user, setUser } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  useEffect(() => { if (user) router.replace("/app"); }, [user, router]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const me = await api<User>(`/auth/${signup ? "register" : "login"}`, "POST",
        { email: f.get("email"), password: f.get("password") });
      setUser(me);
      router.push("/app");
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <form className="auth-card" onSubmit={submit}>
        <h1>{signup ? "Create your account" : "Sign in"}</h1>
        <label>Email<input name="email" type="email" required autoComplete="email" /></label>
        <label>{signup ? "Password (at least 10 characters)" : "Password"}
          <input name="password" type="password" required minLength={signup ? 10 : 1}
            autoComplete={signup ? "new-password" : "current-password"} /></label>
        <button className="button-primary" type="submit" disabled={busy}>
          {signup ? "Create account" : "Sign in"}</button>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="muted">
          {signup ? <>Already registered? <Link href="/login">Sign in</Link></>
            : <>New here? <Link href="/signup">Create an account</Link></>}
        </p>
      </form>
    </div>
  );
}
