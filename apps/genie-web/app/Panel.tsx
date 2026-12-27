"use client";
import { useState } from "react";
import { call, Preview, rupees, Turn } from "./api";
import Data from "./Data";
import GoogleButton from "./GoogleButton";
import Tracker from "./Tracker";

type Chat = { id: string; title: string };
type Order = {
  order_id: string; status: string; total_paise: number; restaurant_id: string; rating?: number;
};
type Profile = {
  diet: string; allergens: string[]; default_budget: number;
  city: string; address: { line1: string };
};
type Usual = { dish_id: string; name: string; restaurant_name: string };
type Memory = { usual_dishes: Usual[]; ignored_dish_ids: string[] };
type Props = {
  token: string;
  disabled: boolean;
  tab: string; // "" is the chat view
  onTab: (tab: string) => void;
  onOpen: (id: string, turns: Turn[], pending: Preview | null) => void;
};

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];

export default function Panel({ token, disabled, tab, onTab, onOpen }: Props) {
  const [chats, setChats] = useState<Chat[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [note, setNote] = useState("");
  const [memory, setMemory] = useState<Memory | null>(null);
  const prefs = "/api/v1/users/me/preferences";

  async function act(work: () => Promise<void>) {
    setNote("");
    try {
      await work();
    } catch (e) {
      setNote((e as Error).message);
    }
  }

  const loadOrders = async () => setOrders(await call<Order[]>("/api/v1/orders", token));

  const show = (name: string) =>
    act(async () => {
      onTab(name === "Chat" ? "" : name);
      if (name === "Chats") setChats(await call<Chat[]>("/agent/chats", token));
      if (name === "Orders") await loadOrders();
      if (name === "Profile") {
        setProfile(await call<Profile>("/api/v1/users/me", token));
        setMemory(await call<Memory>(prefs, token));
      }
    });

  return (
    <nav className="mt-2">
      {["Chat", "Chats", "Orders", "Data", "Profile"].map((name) => (
        <button key={name} aria-current={(tab || "Chat") === name ? "page" : undefined}
          disabled={disabled} className={(tab || "Chat") === name ? "bg-slip" : ""}
          onClick={() => show(name)}>
          {name}
        </button>
      ))}
      {note && <p role="status">{note}</p>}

      {tab === "Chats" && (
        <ul className="rounded-lg bg-slip p-3">
          {!chats.length && <li>No past chats yet.</li>}
          {chats.map((c) => (
            <li key={c.id}>
              <button disabled={disabled} onClick={() => act(async () => {
                const past = await call<{ turns: Turn[]; pending_order: Preview | null }>(
                  `/agent/chats/${c.id}`, token);
                onOpen(c.id, past.turns, past.pending_order);
                onTab("");
              })}>
                {c.title}
              </button>
            </li>
          ))}
        </ul>
      )}

      {tab === "Orders" && (
        <ul className="space-y-2 rounded-lg bg-slip p-3">
          {!orders.length && <li>No orders yet.</li>}
          {orders.map((o) => (
            <li key={o.order_id} className="flex flex-wrap items-center gap-3">
              <span>{o.order_id}</span>
              <span>{o.status.replaceAll("_", " ").toLowerCase()}</span>
              <span>{rupees(o.total_paise)}</span>
              {o.status === "DELIVERED" && (
                <select aria-label={`Rate order ${o.order_id}`} value={o.rating ?? ""}
                  onChange={(e) => {
                    const stars = Number(e.target.value);
                    act(async () => {
                      await call(`/api/v1/orders/${o.order_id}/rating`, token, { stars });
                      await loadOrders();
                    });
                  }}>
                  <option value="" disabled>Rate</option>
                  {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}/5</option>)}
                </select>
              )}
              {!["DELIVERED", "CANCELLED"].includes(o.status) && (
                <Tracker token={token} orderId={o.order_id} />
              )}
              {["PLACED", "ACCEPTED"].includes(o.status) && (
                <button className="text-chilli" onClick={() => act(async () => {
                  await call(`/api/v1/orders/${o.order_id}/cancel`, token,
                    { reason: "Cancelled in web app" });
                  await loadOrders();
                })}>
                  Cancel order
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {tab === "Profile" && profile && (
        <form className="space-y-2 rounded-lg bg-slip p-3" onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          act(async () => {
            await call("/api/v1/users/me", token, {
              diet: f.get("diet"),
              allergens: f.getAll("allergens"),
              default_budget: Number(f.get("budget")),
              // Sent only when changed: a new address resets the map point to the city centre.
              ...((f.get("city") !== profile.city || f.get("line1") !== profile.address.line1) && {
                city: f.get("city"),
                address: { line1: f.get("line1") },
              }),
            }, "PATCH");
            setProfile(await call<Profile>("/api/v1/users/me", token));
            setNote("Profile saved");
          });
        }}>
          <select name="diet" aria-label="Diet" defaultValue={profile.diet}>
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
            <option value="nonveg">Non-vegetarian</option>
          </select>
          <fieldset>
            <legend>Allergies</legend>
            {ALLERGENS.map((a) => (
              <label key={a} className="mr-3 inline-block">
                <input type="checkbox" name="allergens" value={a} className="mr-1 !w-auto"
                  defaultChecked={profile.allergens.includes(a)} />
                {a.replace("_", " ")}
              </label>
            ))}
          </fieldset>
          <input name="budget" type="number" required min={1} max={100000}
            aria-label="Usual budget in rupees" defaultValue={profile.default_budget} />
          <select name="city" aria-label="City" defaultValue={profile.city}>
            {CITIES.map((c) => <option key={c}>{c}</option>)}
          </select>
          <input name="line1" required maxLength={200} aria-label="Delivery address"
            defaultValue={profile.address.line1} />
          <button className="bg-leaf text-white">Save profile</button>
        </form>
      )}
      {tab === "Profile" && memory && (
        <section className="mt-2 rounded-lg bg-slip p-3">
          <h2 className="font-semibold">Your usuals</h2>
          {!memory.usual_dishes.length && <p>Dishes you order will appear here.</p>}
          <ul>
            {memory.usual_dishes.map((d) => (
              <li key={d.dish_id}>
                {d.name}, {d.restaurant_name}
                <button onClick={() => act(async () =>
                  setMemory(await call<Memory>(prefs, token,
                    { ignored_dish_ids: [...memory.ignored_dish_ids, d.dish_id] }, "PATCH")))}>
                  Forget
                </button>
              </li>
            ))}
          </ul>
          {!!memory.ignored_dish_ids.length && (
            <button onClick={() => act(async () =>
              setMemory(await call<Memory>(prefs, token, { ignored_dish_ids: [] }, "PATCH")))}>
              Restore forgotten dishes
            </button>
          )}
        </section>
      )}
      {tab === "Profile" && (
        <section className="mt-2 rounded-lg bg-slip p-3">
          <h2 className="font-semibold">Link Google sign-in</h2>
          <GoogleButton onCredential={(credential) => act(async () => {
            await call("/api/v1/auth/google/link", token, { credential });
            setNote("Google account linked");
          })} />
        </section>
      )}
      {tab === "Data" && <Data token={token} />}
    </nav>
  );
}
