import { useCallback, useEffect, useState } from "react";
import { api, errorText } from "../api";
import type { BranchDetail, ExchangeView, SessionView } from "../types";

export interface SessionController {
  session: SessionView;
  branch: BranchDetail | null;
  activeBranchId: string;
  pendingText: string | null;
  error: string | null;
  selectBranch: (branchId: string) => void;
  send: (text: string) => Promise<boolean>;
  sendVoice: (text: string, warmupId?: string | null) => Promise<ExchangeView | null>;
  completePlayback: (exchangeId: string) => Promise<boolean>;
  fork: (exchangeId: string) => Promise<void>;
  finish: (diagnosis: string | null) => Promise<boolean>;
  clearError: () => void;
}

/** Owns the conversation state of one session: branches, active branch, sending, forking. */
export function useSession(initial: SessionView, initialBranchId?: string): SessionController {
  const [session, setSession] = useState<SessionView>(initial);
  const [activeBranchId, setActiveBranchId] = useState<string>(
    () => initial.branches.find((b) => b.id === initialBranchId)?.id ?? initial.branches[0].id,
  );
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

  const sendExchange = useCallback(
    async (text: string, awaitPlayback: boolean, warmupId?: string | null): Promise<ExchangeView | null> => {
      setPendingText(text);
      setError(null);
      try {
        const exchange = await api.sendMessage(activeBranchId, text, awaitPlayback, warmupId);
        setBranch((prev) =>
          prev && prev.id === activeBranchId
            ? { ...prev, head_exchange_id: exchange.id, exchanges: [...prev.exchanges, exchange] }
            : prev,
        );
        // A refresh failure must not make a successfully saved turn look unsent.
        await refreshSession().catch(() => undefined);
        return exchange;
      } catch (err) {
        setError(errorText(err));
        return null;
      } finally {
        setPendingText(null);
      }
    },
    [activeBranchId, refreshSession],
  );

  const send = useCallback(async (text: string) => Boolean(await sendExchange(text, false)), [sendExchange]);
  const sendVoice = useCallback((text: string, warmupId?: string | null) => sendExchange(text, true, warmupId), [sendExchange]);

  const completePlayback = useCallback(async (exchangeId: string): Promise<boolean> => {
    try {
      const updated = await api.completePlayback(exchangeId);
      setBranch((prev) => prev ? { ...prev, exchanges: prev.exchanges.map((ex) => ex.id === updated.id ? updated : ex) } : prev);
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    }
  }, []);

  const finish = useCallback(async (diagnosis: string | null): Promise<boolean> => {
    setError(null);
    try {
      const done = await api.finishBranch(activeBranchId, diagnosis);
      setBranch((prev) => (prev && prev.id === done.id ? { ...prev, finished: done.finished, diagnosis: done.diagnosis } : prev));
      await refreshSession().catch(() => undefined);
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    }
  }, [activeBranchId, refreshSession]);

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
    sendVoice,
    completePlayback,
    fork,
    finish,
    clearError: () => setError(null),
  };
}
