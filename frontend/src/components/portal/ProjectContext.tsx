"use client";

import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, errorText, Project, Version } from "@/lib/api";
import { EMPTY_HISTORY, History } from "@/lib/history";

interface Ctx {
  project: Project;
  datasets: Version[];
  selected: string;
  setSelected: (id: string) => void;
  version: Version | undefined;
  history: History;
  setHistory: (h: History | ((h: History) => History)) => void;
  canEdit: boolean;
  reload: (select?: string) => Promise<void>;
  /** Called after a pipeline, import or model creates a version. */
  created: (id: string) => Promise<void>;
  upload: (file: File) => Promise<boolean>;
  notice: string;
}

const Context = createContext<Ctx | null>(null);

export function useProject(): Ctx {
  const value = useContext(Context);
  if (!value) throw new Error("useProject needs a ProjectProvider");
  return value;
}

export function ProjectProvider({ projectId, children }: { projectId: string; children: ReactNode }) {
  const [project, setProject] = useState<Project>();
  const [datasets, setDatasets] = useState<Version[]>([]);
  const [selected, setSelected] = useState("");
  const [history, setHistory] = useState<History>(EMPTY_HISTORY);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");

  const reload = useCallback(async (select?: string) => {
    const rows = await api<Version[]>(`/projects/${projectId}/datasets?size=200`);
    setDatasets(rows);
    setSelected((old) => select ?? (rows.some((r) => r.id === old) ? old : rows[0]?.id ?? ""));
  }, [projectId]);

  useEffect(() => {
    setProject(undefined);
    setFailure("");
    setHistory(EMPTY_HISTORY);
    Promise.all([api<Project>(`/projects/${projectId}`).then(setProject), reload()])
      .catch((e) => setFailure(errorText(e)));
  }, [projectId, reload]);

  const created = useCallback(async (id: string) => {
    setHistory(EMPTY_HISTORY);
    await reload(id);
  }, [reload]);

  const upload = useCallback(async (file: File) => {
    setNotice(`Uploading ${file.name}`);
    const form = new FormData();
    form.append("file", file);
    try {
      const v = await api<Version>(`/projects/${projectId}/datasets`, "POST", form);
      await created(v.id);
      setNotice("");
      return true;
    } catch (e) {
      setNotice(errorText(e));
      return false;
    }
  }, [projectId, created]);

  const value = useMemo<Ctx | null>(() => project ? ({
    project, datasets, selected, setSelected, version: datasets.find((d) => d.id === selected),
    history, setHistory, canEdit: project.role !== "viewer", reload, created, upload, notice,
  }) : null, [project, datasets, selected, history, reload, created, upload, notice]);

  if (failure) return <p className="panel error" role="alert">{failure}</p>;
  if (!value) return <p className="muted" role="status">Loading project</p>;
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
