import type { Step } from "./api";

export interface History { past: Step[][]; steps: Step[]; future: Step[][] }

export const EMPTY_HISTORY: History = { past: [], steps: [], future: [] };

export const push = (h: History, steps: Step[]): History =>
  ({ past: [...h.past.slice(-99), h.steps], steps, future: [] });
