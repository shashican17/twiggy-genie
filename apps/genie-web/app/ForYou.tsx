"use client";
import { useEffect, useState } from "react";
import { call, rupees } from "./api";

type Item = { dish_id: string; name: string; restaurant_name: string; total_paise: number;
  eta_minutes: number; reasons: string[] };

export default function ForYou({ token, onPick }: { token: string; onPick: (t: string) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  useEffect(() => {
    call<{ items: Item[] }>("/api/v1/recommendations", token)
      .then((r) => setItems(r.items))
      .catch(() => setItems([]));
  }, [token]);

  if (!items.length) return null;
  return (
    <details className="mt-2 rounded-lg bg-slip p-3 text-sm">
      <summary className="cursor-pointer font-semibold">For you</summary>
      <ul className="mt-2 space-y-2">
        {items.map((d) => (
          <li key={d.dish_id}>
            <button type="button" className="border border-leaf text-leaf"
              onClick={() => onPick(`Add ${d.name} (${d.dish_id}) to my cart`)}>
              {d.name}
            </button>{" "}
            {d.restaurant_name}, {rupees(d.total_paise)}, {d.eta_minutes} min.{" "}
            {d.reasons.join(". ")}.
          </li>
        ))}
      </ul>
    </details>
  );
}
