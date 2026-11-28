import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { Debrief } from "./types";

interface DebriefState {
  debrief: Debrief | null;
  error: string | null;
}

/** Loads the teaching debrief again when the turn, playback, or completion state changes. */
export function useDebrief(branchId: string | null, revision: string, enabled: boolean): DebriefState {
  const [state, setState] = useState<(DebriefState & { key: string }) | null>(null);
  const key = enabled && branchId ? `${branchId}:${revision}` : null;

  useEffect(() => {
    if (!key || !branchId) return;
    let cancelled = false;
    api.debrief(branchId)
      .then((debrief) => { if (!cancelled) setState({ key, debrief, error: null }); })
      .catch((err) => { if (!cancelled) setState({ key, debrief: null, error: errorText(err) }); });
    return () => { cancelled = true; };
  }, [branchId, key]);

  return state && state.key === key ? state : { debrief: null, error: null };
}
