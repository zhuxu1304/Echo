import { useCallback, useState } from "react";

const STORAGE_KEY = "moodpatient.devMode";

function readStored(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false; // storage unavailable (e.g. privacy mode): default to immersive practice
  }
}

/** Practice mode preference. Keep the storage key used by earlier versions. */
export function useCoachingMode(): [boolean, (value: boolean) => void] {
  const [coachingMode, setCoachingMode] = useState<boolean>(readStored);

  const update = useCallback((value: boolean) => {
    setCoachingMode(value);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(value));
    } catch {
      // ignore: the flag still applies for this page view
    }
  }, []);

  return [coachingMode, update];
}
