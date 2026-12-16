import { useEffect, useState } from "react";

/** Re-renders once per minute so relative times (`timeSince`) stay fresh. */
export function useNowMinute(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const tick = () => setNow(new Date());
    const id = window.setInterval(tick, 60_000);
    return () => window.clearInterval(id);
  }, []);
  return now;
}