"use client";
import { useEffect, useState } from "react";
import { call } from "./api";

type Now = { available: boolean; stale?: boolean; condition?: string; temperature_c?: number;
  fetched_at?: string };

export default function Weather({ token }: { token: string }) {
  const [now, setNow] = useState<Now | null>(null);
  useEffect(() => {
    call<Now>("/api/v1/weather", token).then(setNow).catch(() => setNow(null));
  }, [token]);

  if (!now?.available) return null;
  return (
    <p className="mt-2 text-sm">
      {now.stale ? "Earlier weather" : "Weather now"}: {now.condition}, {now.temperature_c}°C
      {" "}(checked {new Date(now.fetched_at!).toLocaleTimeString()}).{" "}
      <a className="underline" href="https://open-meteo.com/" target="_blank" rel="noreferrer">
        Weather data by Open-Meteo.com
      </a>
    </p>
  );
}
