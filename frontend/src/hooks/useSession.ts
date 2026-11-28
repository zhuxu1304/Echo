import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { BranchDetail, SessionView } from "../types";

export interface SessionController {
  session: SessionView;
  branch: BranchDetail | null;
  activeBranchId: string;
  pendingText: string | null;
  error: string | null;
  selectBranch: (branchId: string) => void;
  send: (text: string) => Promise<boolean>;
  fork: (exchangeId: string) => Promise<void>;
  clearError: () => void;
}

/** Owns the conversation state of one session: branches, active branch, sending, forking. */
export function useSession(initial: SessionView): SessionController {
  const [session, setSession] = useState<SessionView>(initial);
  const [activeBranchId, setActiveBranchId] = useState<string>(initial.branches[0].id);
  const [branch, setBranch] = useState<BranchDetail | null>(null);
  const [pendingText, setPendingText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getBranch(activeBranchId)
      .then((detail) => {
        if (!cancelled) setBranch(detail);
      })
      .catch((err) => {
        if (!cancelled) setError(errorText(err));
      });
    return () => {
      cancelled = true;
    };
  }, [activeBranchId]);

  const refreshSession = useCallback(async () => {
    setSession(await api.getSession(initial.id));
  }, [initial.id]);

  const send = useCallback(
    async (text: string): Promise<boolean> => {
      setPendingText(text);
      setError(null);
      try {
        const exchange = await api.sendMessage(activeBranchId, text);
        setBranch((prev) =>
          prev && prev.id === activeBranchId
            ? { ...prev, head_exchange_id: exchange.id, exchanges: [...prev.exchanges, exchange] }
            : prev,
        );
        await refreshSession();
        return true;
      } catch (err) {
        setError(errorText(err));
        return false;
      } finally {
        setPendingText(null);
      }
    },
    [activeBranchId, refreshSession],
  );

  const fork = useCallback(
    async (exchangeId: string) => {
      setError(null);
      try {
        const created = await api.fork(session.id, exchangeId);
        await refreshSession();
        setActiveBranchId(created.id);
      } catch (err) {
        setError(errorText(err));
      }
    },
    [session.id, refreshSession],
  );

  return {
    session,
    branch,
    activeBranchId,
    pendingText,
    error,
    selectBranch: setActiveBranchId,
    send,
    fork,
    clearError: () => setError(null),
  };
}
