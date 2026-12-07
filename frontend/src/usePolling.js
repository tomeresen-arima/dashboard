import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

export function usePolling(path, interval = 5000) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [lastUpdate, setLastUpdate] = useState(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    let timer;
    async function tick() {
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
      timer = setTimeout(tick, interval);
    }
    tick();
    return () => {
      mounted.current = false;
      clearTimeout(timer);
    };
  }, [path, interval]);

  return { data, error, lastUpdate };
}