import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { Debrief } from "./types";

interface DebriefState {
  debrief: Debrief | null;
  error: string | null;
}

/** Loads the teaching debrief again when the turn, playback, or completion state changes. */
export function useDebrief(branchId: string | null, revision: string, enabled: boolean): DebriefState {
  const [state, setState] = useState<DebriefState>({ debrief: null, error: null });

  useEffect(() => {
    if (!enabled || !branchId) {
      setState({ debrief: null, error: null });
      return;
    }
    let cancelled = false;
    api.debrief(branchId)
      .then((debrief) => { if (!cancelled) setState({ debrief, error: null }); })
      .catch((err) => { if (!cancelled) setState({ debrief: null, error: errorText(err) }); });
    return () => { cancelled = true; };
  }, [branchId, revision, enabled]);

  return state;
}
