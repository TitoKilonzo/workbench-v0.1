import type { IconName } from "@/components/Icon";

export interface Section { slug: string; label: string; icon: IconName; blurb: string }

export const GROUPS: { title: string; items: Section[] }[] = [
  { title: "Data", items: [
    { slug: "datasets", label: "Datasets", icon: "database", blurb: "Upload files and browse versions" },
    { slug: "connect", label: "Connections", icon: "plug", blurb: "Import from PostgreSQL or MySQL" },
    { slug: "profile", label: "Profile", icon: "scan", blurb: "Quality checks and distributions" },
    { slug: "clean", label: "Clean", icon: "sliders", blurb: "Build and run a cleaning pipeline" },
  ] },
  { title: "Analyse", items: [
    { slug: "charts", label: "Charts", icon: "chart", blurb: "Build and save charts" },
    { slug: "dashboard", label: "Dashboard", icon: "grid", blurb: "Saved charts on one page" },
    { slug: "sql", label: "SQL", icon: "terminal", blurb: "Query datasets with SQL" },
    { slug: "model", label: "Models", icon: "spark", blurb: "Train, compare and forecast" },
  ] },
  { title: "Operate", items: [
    { slug: "schedules", label: "Schedules", icon: "clock", blurb: "Run pipelines automatically" },
    { slug: "lineage", label: "Lineage", icon: "flow", blurb: "How each dataset and model was made" },
    { slug: "export", label: "Export and reports", icon: "download", blurb: "Reports, files and scripts" },
    { slug: "team", label: "Team", icon: "users", blurb: "Members and comments" },
  ] },
];

export const SECTIONS = GROUPS.flatMap((g) => g.items);
export const sectionFor = (slug: string) => SECTIONS.find((s) => s.slug === slug);
