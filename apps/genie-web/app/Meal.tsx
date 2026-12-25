"use client";
import { useEffect, useState } from "react";
import { call } from "./api";

type Meal = {
  period: string;
  open_restaurants: number;
  dish_ideas: { name: string; fastest_eta_minutes: number }[];
};

export default function Meal({ token, onPick }: { token: string; onPick: (t: string) => void }) {
  const [meal, setMeal] = useState<Meal | null>(null);
  useEffect(() => {
    call<Meal>("/api/v1/meal-period", token).then(setMeal).catch(() => setMeal(null));
  }, [token]);

  if (!meal) return null;
  if (!meal.open_restaurants) return <p className="mt-2 text-sm">No restaurants are open now.</p>;
  if (!meal.dish_ideas.length) return null;
  return (
    <div className="mt-2 text-sm">
      <span>Ideas for {meal.period}: </span>
      {meal.dish_ideas.slice(0, 3).map((d) => (
        <button key={d.name} type="button" className="mr-2 border border-leaf text-leaf"
          onClick={() => onPick(`Order ${d.name}`)}>
          {d.name}, {d.fastest_eta_minutes} min
        </button>
      ))}
    </div>
  );
}
