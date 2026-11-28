import { useCallback, useState } from "react";

const STORAGE_KEY = "moodpatient.devMode";

function readStored(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false; // storage unavailable (e.g. privacy mode): default to student view
  }
}

/** Developer mode ("god view") flag, persisted in localStorage. */
export function useDevMode(): [boolean, (value: boolean) => void] {
  const [devMode, setDevMode] = useState<boolean>(readStored);

  const update = useCallback((value: boolean) => {
    setDevMode(value);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(value));
    } catch {
      // ignore: the flag still applies for this page view
    }
  }, []);

  return [devMode, update];
}
