"use client";
import { rupees, Step } from "./api";

type Dish = {
  id: string; name: string; price_paise: number; rating: number;
  veg_type: string; allergens: string[];
};
type Props = { trace?: Step[]; disabled: boolean; onPick: (message: string) => void };

/** Dishes from the turn's actual search_dishes results. */
export default function Cards({ trace, disabled, onPick }: Props) {
  const found = trace?.findLast((s) => s.ok && s.tool === "search_dishes");
  const dishes: Dish[] = found?.result?.items?.slice(0, 4) ?? [];
  if (!dishes.length) return null;
  return (
    <ul className="mt-2 grid gap-2 sm:grid-cols-2">
      {dishes.map((d) => (
        <li key={d.id} className="rounded-lg bg-slip p-3">
          <p className="font-semibold">{d.name}</p>
          <p>{rupees(d.price_paise)}, rated {d.rating}</p>
          <p className="text-sm text-ink/70">
            {d.veg_type}. Listed allergens: {d.allergens ? d.allergens.join(", ") || "none" : "unknown"}
          </p>
          <button className="mt-1 border border-leaf text-leaf" disabled={disabled}
            onClick={() => onPick(`Add ${d.name} (${d.id}) to my cart`)}>
            Choose
          </button>
        </li>
      ))}
    </ul>
  );
}
