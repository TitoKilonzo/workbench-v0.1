import Link from "next/link";

export default function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="logo" aria-label="Analytics Workbench, home">
      <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
        <rect width="26" height="26" rx="5" fill="#c6ff00" />
        <path d="M6 19V13M11 19V7M16 19v-8M21 19V9" stroke="#0b1b33" strokeWidth="2.4"
          strokeLinecap="round" />
      </svg>
      <span>Analytics Workbench</span>
    </Link>
  );
}
