"use client";
import { useEffect, useRef, useState } from "react";
import { call } from "./api";

/** Renders nothing until GOOGLE_CLIENT_ID is configured on the server. */
export default function GoogleButton({ onCredential }: { onCredential: (c: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const handler = useRef(onCredential);
  handler.current = onCredential;
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let gone = false;
    call<{ client_id: string }>("/api/v1/auth/google/config").then(({ client_id }) => {
      if (!client_id || gone) return;
      const draw = () => {
        const id = (window as any).google.accounts.id;
        id.initialize({ client_id, callback: (r: any) => handler.current(r.credential) });
        if (box.current) id.renderButton(box.current, { theme: "outline", width: 300 });
      };
      if ((window as any).google?.accounts) return draw();
      const script = document.createElement("script");
      script.src = "https://accounts.google.com/gsi/client";
      script.onload = () => !gone && draw();
      script.onerror = () => setFailed(true);
      document.head.appendChild(script);
    }).catch(() => setFailed(true));
    return () => {
      gone = true;
    };
  }, []);

  if (failed) return <p className="text-sm">Google sign-in could not load.</p>;
  return <div ref={box} />;
}
