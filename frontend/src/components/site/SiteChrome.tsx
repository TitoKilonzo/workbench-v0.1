"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import Icon from "../Icon";
import Logo from "../Logo";
import { useSession } from "@/lib/session";

export const SITE_LINKS = [
  { href: "/features", label: "Features" },
  { href: "/security", label: "Security" },
  { href: "/about", label: "About" },
  { href: "/contact", label: "Contact" },
] as const;

export function SiteHeader() {
  const path = usePathname();
  const { user } = useSession();
  const [open, setOpen] = useState(false);
  return (
    <header className="site-header" data-open={open}>
      <div className="bar">
        <Logo />
        <button className="menu-toggle" aria-expanded={open} aria-controls="site-menu"
          aria-label="Menu" onClick={() => setOpen(!open)}>
          <Icon name={open ? "close" : "menu"} />
        </button>
        <nav className="site-nav" id="site-menu" aria-label="Main">
          {SITE_LINKS.map((l) => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)}
              aria-current={path === l.href ? "page" : undefined}>{l.label}</Link>
          ))}
        </nav>
        <div className="site-actions">
          {user ? (
            <Link className="btn btn-lime" href="/app">Open portal</Link>
          ) : (
            <>
              <Link className="btn btn-ghost" href="/login">Sign in</Link>
              <Link className="btn btn-lime" href="/signup">Create account</Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="stack">
          <Logo />
          <p>Every cleaning step, chart and model is recorded as data, so results can be
            reviewed, repeated and handed over.</p>
        </div>
        <div>
          <h4>Product</h4>
          <ul>
            <li><Link href="/features">Features</Link></li>
            <li><Link href="/security">Security</Link></li>
            <li><Link href="/login">Sign in</Link></li>
          </ul>
        </div>
        <div>
          <h4>Company</h4>
          <ul>
            <li><Link href="/about">About</Link></li>
            <li><Link href="/contact">Contact</Link></li>
          </ul>
        </div>
      </div>
    </footer>
  );
}
