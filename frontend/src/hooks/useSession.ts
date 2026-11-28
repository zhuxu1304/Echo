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
  fork: (exchangeId: string) => Promise<boolean>;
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
        setSession((prev) => ({
          ...prev, branches: prev.branches.map((b) =>
            b.id === activeBranchId ? { ...b, head_exchange_id: exchange.id } : b),
        }));
        return exchange;
      } catch (err) {
        setError(errorText(err));
        return null;
      } finally {
        setPendingText(null);
      }
    },
    [activeBranchId],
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
      setSession((prev) => ({ ...prev, branches: prev.branches.map((b) => b.id === done.id ? done : b) }));
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    }
  }, [activeBranchId]);

  const fork = useCallback(
    async (exchangeId: string) => {
      setError(null);
      try {
        const created = await api.fork(session.id, exchangeId);
        setSession((prev) => ({ ...prev, branches: [...prev.branches.filter((b) => b.id !== created.id), created] }));
        setActiveBranchId(created.id);
        return true;
      } catch (err) {
        setError(errorText(err));
        return false;
      }
    },
    [session.id],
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
