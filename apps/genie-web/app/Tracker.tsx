"use client";
import { useEffect, useState } from "react";
import { call, stream } from "./api";

type Order = { status: string; history: { status: string; at: string }[] };

const finished = (o: Order) => ["DELIVERED", "CANCELLED"].includes(o.status);
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export default function Tracker({ token, orderId }: { token: string; orderId: string }) {
  const [order, setOrder] = useState<Order | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const url = `/api/v1/orders/${orderId}`;
    let done = false;
    const show = (o: Order) => {
      if (controller.signal.aborted) return;
      setOrder(o);
      setNote("");
      done = finished(o);
    };

    (async () => {
      let failures = 0;
      while (!done && !controller.signal.aborted) {
        try {
          // After two failed streams, fall back to polling.
          if (failures < 2) {
            await stream(`${url}/events`, token, undefined,
              (e) => show(e as unknown as Order), controller.signal);
          } else {
            show(await call<Order>(url, token));
          }
        } catch (e) {
          if ([401, 404].includes((e as { status?: number }).status ?? 0)) return;
          failures += 1;
          setNote("Connection lost. Retrying…");
        }
        if (!done) await wait(3000);
      }
    })();
    return () => controller.abort();
  }, [token, orderId]);

  return (
    <div className="mt-2 w-full rounded-lg bg-slip p-3" aria-live="polite">
      <p className="font-semibold">Order {orderId}</p>
      <ol>
        {order?.history.map((h) => (
          <li key={h.status}>
            {h.status.replaceAll("_", " ").toLowerCase()} at {new Date(h.at).toLocaleTimeString()}
          </li>
        ))}
      </ol>
      {note && <p className="text-sm">{note}</p>}
    </div>
  );
}
