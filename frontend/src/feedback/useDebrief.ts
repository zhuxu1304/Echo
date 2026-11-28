import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { Debrief } from "./types";

interface DebriefState {
  debrief: Debrief | null;
  error: string | null;
}

/** Loads the teaching debrief of a branch; refreshes when the branch head changes. */
export function useDebrief(branchId: string | null, headId: string | null, enabled: boolean): DebriefState {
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
  }, [branchId, headId, enabled]);

  return state;
}
