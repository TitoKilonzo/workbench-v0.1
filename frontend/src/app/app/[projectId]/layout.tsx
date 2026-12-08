"use client";

import { useParams } from "next/navigation";
import { ReactNode } from "react";
import { ProjectProvider } from "@/components/portal/ProjectContext";

export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { projectId } = useParams<{ projectId: string }>();
  return <ProjectProvider projectId={projectId}>{children}</ProjectProvider>;
}
