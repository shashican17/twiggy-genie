"use client";
import { useCallback, useEffect, useState } from "react";
import { call, rupees } from "./api";

type Item = { dish_id: string; name: string; restaurant_name: string; total_paise: number;
  eta_minutes: number; reasons: string[] };
type Place = { restaurant_id: string; name: string; best_dish: string };

export default function ForYou({ token, onPick }: { token: string; onPick: (t: string) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [liked, setLiked] = useState<string[]>([]);
  const load = useCallback(() => {
    call<{ items: Item[]; restaurants: Place[] }>("/api/v1/recommendations", token)
      .then((r) => {
        setItems(r.items);
        setPlaces(r.restaurants);
      })
      .catch(() => setItems([]));
  }, [token]);
  useEffect(load, [load]);

  async function rate(dish_id: string, value: number) {
    try {
      await call("/api/v1/recommendations/feedback", token, { dish_id, value });
      if (value > 0) setLiked((all) => [...all, dish_id]);
      load();
    } catch {
      // The list is unchanged, so the user can simply press again.
    }
  }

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
            {d.reasons.join(". ")}.{" "}
            <button type="button" aria-pressed={liked.includes(d.dish_id)}
              onClick={() => rate(d.dish_id, 1)}>
              {liked.includes(d.dish_id) ? "Liked" : "Like"}
            </button>
            <button type="button" onClick={() => rate(d.dish_id, -1)}>Not for me</button>
          </li>
        ))}
      </ul>
      {!!places.length && (
        <p className="mt-2">
          Restaurants for you: {places.map((p) => `${p.name} (${p.best_dish})`).join(", ")}
        </p>
      )}
    </details>
  );
}
