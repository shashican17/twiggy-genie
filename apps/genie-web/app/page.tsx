"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, Bill, call, Preview, readSession, saveSession, Session, Step, stream, Turn,
} from "./api";
import Cards from "./Cards";
import ForYou from "./ForYou";
import Meal from "./Meal";
import Panel from "./Panel";
import SignIn from "./SignIn";
import Slip from "./Slip";
import Tracker from "./Tracker";
import Voice from "./Voice";
import Weather from "./Weather";

type Reply = {
  conversation_id: string;
  reply: string;
  trace: Step[];
  pending_order: Preview | null;
};

export default function Page() {
  const [token, setToken] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversation, setConversation] = useState<string>();
  const [cart, setCart] = useState<Bill | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("");
  const [live, setLive] = useState({ text: "", steps: [] as string[] });
  const abort = useRef<(() => void) | null>(null);

  const signOut = useCallback(() => {
    saveSession(null);
    setTab("");
    setToken("");
    setTurns([]);
    setConversation(undefined);
    setCart(null);
    setPreview(null);
  }, []);

  const loadCart = useCallback(
    async (t: string) => {
      try {
        setCart(await call<Bill>("/api/v1/carts/current", t));
      } catch (e) {
        if ((e as ApiError).status === 401) signOut();
      }
    },
    [signOut],
  );

  useEffect(() => {
    const saved = readSession()?.access;
    if (saved) {
      setToken(saved);
      loadCart(saved);
    }
  }, [loadCart]);

  const say = (role: Turn["role"], message: string, trace?: Step[], orderId?: string) =>
    setTurns((all) => [...all, { role, text: message, trace, orderId }]);

  async function act(work: () => Promise<void>) {
    setBusy(true);
    try {
      await work();
    } catch (e) {
      if ((e as ApiError).status === 401) return signOut();
      setPreview(null);
      say("genie", (e as Error).message);
    } finally {
      setBusy(false);
    }
    await loadCart(token);
  }

  const send = () =>
    act(async () => {
      const message = text.trim();
      say("user", message);
      setText("");
      setPreview(null);
      let finished = false;
      const controller = new AbortController();
      abort.current = () => controller.abort();
      const run = stream(
        "/agent/chat/stream",
        token,
        { message, conversation_id: conversation },
        (e) => {
          if (e.type === "token") setLive((l) => ({ ...l, text: l.text + e.text }));
          if (e.type === "reset") setLive((l) => ({ ...l, text: "" }));
          if (e.type === "tool_start")
            setLive((l) => ({ ...l, steps: [...l.steps, e.tool.replaceAll("_", " ")] }));
          if (e.type === "error") throw new Error(e.message);
          if (e.type === "done") {
            const r = e as unknown as Reply;
            finished = true;
            setConversation(r.conversation_id);
            say("genie", r.reply, r.trace);
            setPreview(r.pending_order);
          }
        },
        controller.signal,
      );
      try {
        await run;
        if (controller.signal.aborted) say("genie", "Stopped. Check your cart, as some steps may have run.");
        else if (!finished) throw new Error("The reply was cut off. Try again.");
      } finally {
        setLive({ text: "", steps: [] });
      }
    });

  const confirm = () =>
    act(async () => {
      const r = await call<{
        reply: string; pending_order: Preview | null; order: { order_id: string } | null;
      }>(
        `/agent/chat/${conversation}/confirm`,
        token,
        { confirmation_id: preview!.confirmation_id },
      );
      say("genie", r.reply, undefined, r.order?.order_id);
      setPreview(r.pending_order);
    });

  if (!token)
    return (
      <SignIn
        onSession={(session: Session) => {
          saveSession(session);
          setToken(session.access);
          loadCart(session.access);
        }}
      />
    );

  return (
    <main className="mx-auto grid max-w-5xl gap-6 p-4 md:grid-cols-[1fr_20rem]">
      <section className="flex min-h-[80vh] flex-col">
        <header className="flex items-center justify-between">
          <h1 className="text-2xl font-extrabold text-leaf">Genie</h1>
          <div>
            <button onClick={() => { setConversation(undefined); setTurns([]); setPreview(null); setTab(""); }}
              disabled={busy}>
              New chat
            </button>
            <button onClick={signOut}>Sign out</button>
          </div>
        </header>
        <Panel token={token} disabled={busy} tab={tab} onTab={setTab}
          onOpen={(id, past, pending) => {
            setConversation(id);
            setTurns(past);
            setPreview(pending);
          }} />
        {/* Hidden rather than removed, so a draft and live trackers survive switching views. */}
        <div className={tab ? "hidden" : "flex flex-1 flex-col"}>
        <Weather token={token} />
        <Meal token={token} onPick={setText} />
        <ForYou token={token} onPick={setText} />
        <div className="flex-1 space-y-4 py-4" aria-live="polite">
          {!turns.length && <p>Try “a spicy dosa under ₹300”.</p>}
          {turns.map((turn, n) => (
            <div key={n} className={turn.role === "user" ? "text-right" : ""}>
              <p className={`inline-block max-w-prose whitespace-pre-wrap rounded-lg px-4 py-2 text-left ${
                turn.role === "user" ? "bg-leaf text-white" : "bg-slip"}`}>
                {/* Bold only; everything else stays plain text. */}
                {turn.text.split("**").map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}
              </p>
              {turn.orderId && <Tracker token={token} orderId={turn.orderId} />}
              <Cards trace={turn.trace} disabled={busy} onPick={(t) => setText(t)} />
              {!!turn.trace?.length && (
                <ul className="mt-1 text-sm text-ink/70">
                  {turn.trace.map((s, i) => (
                    <li key={i} className={s.ok ? "" : "text-chilli"}>
                      {s.tool.replaceAll("_", " ")}: {s.ok ? "done" : "refused"} ({s.ms} ms)
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
          {busy && (
            <div>
              <p className="whitespace-pre-wrap">{live.text || "Working on it…"}</p>
              <p className="text-sm text-ink/70">{live.steps.join(", ")}</p>
              <button type="button" onClick={() => abort.current?.()}>Stop</button>
            </div>
          )}
        </div>
        <Voice disabled={busy} onText={setText}
          reply={turns.findLast((t) => t.role === "genie")?.text ?? ""} />
        <form className="sticky bottom-0 flex gap-2 bg-paper py-3"
          onSubmit={(e) => { e.preventDefault(); if (text.trim() && !busy) send(); }}>
          <input value={text} maxLength={2000} aria-label="Message"
            placeholder="What would you like to eat?" onChange={(e) => setText(e.target.value)} />
          <button className="bg-leaf text-white" disabled={busy || !text.trim()}>Send</button>
        </form>
        </div>
      </section>
      <Slip cart={cart} preview={preview} busy={busy} onConfirm={confirm}
        onBack={() => setPreview(null)} />
    </main>
  );
}
