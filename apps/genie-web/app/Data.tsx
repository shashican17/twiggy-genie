"use client";
import { useEffect, useState } from "react";
import { call, readSession } from "./api";

type Mapping = Record<string, { table: number; columns: Record<string, string> }>;
type Staged = { upload_id: string; mapping: Mapping; suggested_by: string;
  fields: Record<string, string[]>; tables: { name: string; columns: string[]; rows: number }[] };
type Dataset = { id: string; name: string; restaurants: number; dishes: number; cities: string[];
  mine: boolean; share_code: string | null; active: boolean };

export default function Data({ token }: { token: string }) {
  const [list, setList] = useState<Dataset[]>([]);
  const [staged, setStaged] = useState<Staged | null>(null);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const url = "/api/v1/datasets";
  const load = async () => setList(await call<Dataset[]>(url, token));

  async function act(work: () => Promise<unknown>, reload = true) {
    setNote("");
    try {
      await work();
      if (reload) await load();
    } catch (e) {
      setNote((e as Error).message);
    }
  }
  useEffect(() => {
    act(load, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const choose = (file: File) => act(async () => {
    setNote("Reading the file…");
    const res = await fetch(`${url}/uploads?filename=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { authorization: `Bearer ${readSession()?.access ?? token}` },
      body: file,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error?.message ?? "Upload failed");
    setStaged(data);
    setName(file.name.replace(/\.[^.]+$/, "").slice(0, 60));
    setNote("");
  }, false);

  const change = (kind: string, part: Partial<Mapping[string]>) =>
    setStaged((s) => s && { ...s,
      mapping: { ...s.mapping, [kind]: { ...s.mapping[kind], ...part } } });

  // Reload so the cart, suggestions and chat all start fresh on the new catalogue.
  const use = (id: string | null) => act(async () => {
    await call(`${url}/active`, token, { dataset_id: id }, "PUT");
    location.reload();
  }, false);

  return (
    <section className="mt-2 space-y-3 rounded-lg bg-slip p-3">
      {note && <p role="status">{note}</p>}
      <button onClick={() => use(null)}>Use built-in Twiggy data</button>
      <ul className="space-y-2">
        {list.map((d) => (
          <li key={d.id}>
            <strong>{d.name}</strong>: {d.restaurants} restaurants, {d.dishes} dishes,{" "}
            {d.cities.join(", ")}.{d.share_code && <> Share code: <code>{d.share_code}</code></>}
            <button disabled={d.active} onClick={() => use(d.id)}>
              {d.active ? "In use" : "Use"}
            </button>
            {d.mine && (
              <button className="text-chilli" onClick={() =>
                act(() => call(`${url}/${d.id}`, token, undefined, "DELETE").catch((e) => {
                  if (!(e instanceof SyntaxError)) throw e; // a 204 reply has no body
                }))}>
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
      <label className="block">
        Upload .xlsx, .csv, .json or .zip (up to 5 MB)
        <input type="file" accept=".xlsx,.csv,.json,.zip"
          onChange={(e) => e.target.files?.[0] && choose(e.target.files[0])} />
      </label>
      {staged && (
        <div className="space-y-2">
          <p>Check the columns (suggested by {staged.suggested_by}). Nothing is saved yet.</p>
          <input value={name} aria-label="Dataset name" onChange={(e) => setName(e.target.value)} />
          {Object.entries(staged.fields).map(([kind, fields]) => (
            <fieldset key={kind}>
              <legend className="font-semibold">{kind}</legend>
              <select aria-label={`Table for ${kind}`} value={staged.mapping[kind].table}
                onChange={(e) => change(kind, { table: Number(e.target.value), columns: {} })}>
                {staged.tables.map((t, i) => (
                  <option key={t.name} value={i}>{t.name} ({t.rows} rows)</option>
                ))}
              </select>
              {fields.map((f) => (
                <label key={f} className="flex justify-between gap-2">
                  {f.replaceAll("_", " ")}
                  <select value={staged.mapping[kind].columns[f] ?? ""}
                    onChange={(e) => change(kind, { columns:
                      { ...staged.mapping[kind].columns, [f]: e.target.value } })}>
                    <option value="">not in file</option>
                    {staged.tables[staged.mapping[kind].table].columns.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
              ))}
            </fieldset>
          ))}
          <button className="bg-leaf text-white" onClick={() => act(async () => {
            const r = await call<{ skipped_rows: number; dishes_missing_safety_data: number }>(
              `${url}/uploads/${staged.upload_id}/import`, token,
              { name, mapping: staged.mapping });
            setStaged(null);
            setNote(`Imported. ${r.skipped_rows} rows skipped; ${r.dishes_missing_safety_data} `
              + "dishes lack diet or allergen data and are hidden from restricted users.");
          })}>
            Import
          </button>
        </div>
      )}
      <form className="flex gap-2" onSubmit={(e) => {
        e.preventDefault();
        act(() => call(`${url}/join`, token, { code: code.trim() }));
      }}>
        <input value={code} required minLength={6} placeholder="Share code" aria-label="Share code"
          onChange={(e) => setCode(e.target.value)} />
        <button>Add</button>
      </form>
    </section>
  );
}
