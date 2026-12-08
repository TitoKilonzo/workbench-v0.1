"use client";

import { useRouter } from "next/navigation";
import { ReactNode, useEffect } from "react";
import Shell from "@/components/portal/Shell";
import { useSession } from "@/lib/session";

export default function PortalLayout({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const router = useRouter();
  useEffect(() => { if (user === null) router.replace("/login"); }, [user, router]);
  if (!user) return <p className="muted" style={{ padding: 24 }} role="status">Loading</p>;
  return <Shell>{children}</Shell>;
}
