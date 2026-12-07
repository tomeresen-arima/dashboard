import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";

export function usePolling(path, interval = 5000) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [lastUpdate, setLastUpdate] = useState(null);
  const mounted = useRef(true);
  const timer = useRef(null);
  const tickRef = useRef(null);

  useEffect(() => {
    mounted.current = true;
    async function tick() {
      clearTimeout(timer.current);
      try {
        const d = await api(path);
        if (mounted.current) {
          setData(d);
          setError("");
          setLastUpdate(Date.now());
        }
      } catch (e) {
        if (mounted.current) setError(e.message);
      }
      if (mounted.current) timer.current = setTimeout(tick, interval);
    }
    tickRef.current = tick;
    tick();
    return () => {
      mounted.current = false;
      clearTimeout(timer.current);
    };
  }, [path, interval]);

  const refresh = useCallback(() => tickRef.current?.(), []);

  return { data, error, lastUpdate, refresh };
}
