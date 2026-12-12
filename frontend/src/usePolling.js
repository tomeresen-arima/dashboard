import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";

export function usePolling(path, interval = 5000) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [nonce, setNonce] = useState(0);
  const refresh = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    let alive = true; // per effect run, so an old request cannot overwrite new data
    let timer;
    async function tick() {
      try {
        const d = await api(path);
        if (alive) { setData(d); setError(""); }
      } catch (e) {
        if (alive) setError(e.message);
      }
      if (alive) timer = setTimeout(tick, interval);
    }
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, [path, interval, nonce]);

  return { data, error, refresh };
}
