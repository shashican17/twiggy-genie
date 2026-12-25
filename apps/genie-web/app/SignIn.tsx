"use client";
import { useState } from "react";
import { call, Session } from "./api";
import GoogleButton from "./GoogleButton";

const GUEST = { diet: "veg", allergens: [], city: "Bengaluru", budget: 500 };

type Tokens = { access_token: string; refresh_token: string };
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
const session = (t: Tokens): Session => ({ access: t.access_token, refresh: t.refresh_token });

export default function SignIn({ onSession }: { onSession: (s: Session) => void }) {
  const [joining, setJoining] = useState(false);
  const [credential, setCredential] = useState(""); // set for a first-time Google user
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function run(request: () => Promise<Session>) {
    setError("");
    try {
      onSession(await request());
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <main className="mx-auto max-w-sm space-y-3 px-4 py-16">
      <h1 className="text-4xl font-extrabold text-leaf">Genie</h1>
      <p>Say what you want to eat. You approve the bill before anything is ordered.</p>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const profile = joining && {
            name: f.get("name"),
            city: f.get("city"),
            address: { line1: f.get("line1") },
            diet: f.get("diet"),
            allergens: f.getAll("allergens"),
            default_budget: Number(f.get("budget")),
          };
          if (credential) {
            return void run(async () =>
              session(await call<Tokens>("/api/v1/auth/google", undefined,
                { credential, profile })),
            );
          }
          run(async () =>
            session(
              await call<Tokens>(`/api/v1/auth/${joining ? "signup" : "login"}`, undefined, {
                email,
                password,
                ...profile,
              }),
            ),
          );
        }}
      >
        {joining && (
          <>
            <input name="name" required placeholder="Name" aria-label="Name" />
            <input name="line1" required placeholder="Delivery address" aria-label="Address" />
            <select name="city" aria-label="City" className="w-full rounded-md border p-2">
              {CITIES.map((c) => <option key={c}>{c}</option>)}
            </select>
            <select name="diet" aria-label="Diet" className="w-full rounded-md border p-2">
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>
            <fieldset>
              <legend>Allergies</legend>
              {ALLERGENS.map((a) => (
                <label key={a} className="mr-3 inline-block">
                  <input type="checkbox" name="allergens" value={a} className="mr-1 !w-auto" />
                  {a.replace("_", " ")}
                </label>
              ))}
            </fieldset>
            <input name="budget" type="number" required min={1} max={100000} defaultValue={500}
              aria-label="Usual budget in rupees" />
          </>
        )}
        {!credential && (
          <>
        <input type="email" required placeholder="Email" aria-label="Email" value={email}
          onChange={(e) => setEmail(e.target.value)} />
        <input type="password" required minLength={8} placeholder="Password" aria-label="Password"
          value={password} onChange={(e) => setPassword(e.target.value)} />
          </>
        )}
        <button className="w-full bg-leaf text-white">
          {joining ? "Create account" : "Sign in"}
        </button>
        <button type="button" className="w-full" onClick={() => setJoining(!joining)}>
          {joining ? "I already have an account" : "Create an account"}
        </button>
      </form>
      <button
        className="w-full border border-leaf text-leaf"
        onClick={() =>
          run(async () => ({
            access: (await call<{ token: string }>("/api/eval/token", undefined, GUEST)).token,
          }))
        }
      >
        Try as a vegetarian guest in Bengaluru
      </button>
      <GoogleButton onCredential={async (c) => {
        setError("");
        try {
          const r = await call<Tokens & { needs_profile?: boolean }>(
            "/api/v1/auth/google", undefined, { credential: c });
          if (!r.needs_profile) return onSession(session(r));
          setCredential(c);
          setJoining(true);
        } catch (e) {
          setError((e as Error).message);
        }
      }} />
      {error && <p role="alert" className="text-chilli">{error}</p>}
    </main>
  );
}
