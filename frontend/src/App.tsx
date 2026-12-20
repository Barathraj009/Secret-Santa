import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";
import { api, session } from "./api";

// ---------- tiny hash router + helpers ----------
const useHash = () => {
  const [h, setH] = useState(location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => { setH(location.hash.slice(1) || "/"); window.scrollTo(0, 0); };
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  return h;
};
const go = (p: string) => { location.hash = p; };
const logout = () => { session.set(null); location.hash = "#/"; location.reload(); };

function useLoad<T = any>(fn: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => { fn().then((d) => { setData(d); setError(""); }).catch((e) => setError(e.message)); }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, reload };
}

function Notice({ msg, kind = "error" }: { msg: string; kind?: "error" | "ok" }) {
  if (!msg) return null;
  return <p className={`rise rounded-xl px-4 py-2 text-sm ${kind === "error" ? "bg-crimson/10 text-crimson-dark" : "bg-pine/10 text-pine"}`}>{msg}</p>;
}

const money = (n: number) => `$${n}`;
const fmtDate = (d: string) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const STATUS: Record<string, string> = { open: "bg-gold/30 text-pine-dark", drawn: "bg-pine text-cream", completed: "bg-crimson text-cream" };
const Status = ({ s }: { s: string }) => <span className={`badge ${STATUS[s]}`}>{s === "open" ? "Open" : s === "drawn" ? "Drawn" : "Completed"}</span>;

// ---------- layout ----------
const flakes = Array.from({ length: 16 }, (_, i) => ({ left: (i * 37) % 100, dur: 9 + (i % 7) * 2, delay: -(i * 1.7), size: 10 + (i % 4) * 4 }));

function Layout({ children }: { children: ReactNode }) {
  const authed = !!session.token;
  return (
    <div className="relative min-h-screen overflow-x-hidden bg-gradient-to-b from-cream via-cream to-cream-dark">
      {flakes.map((f, i) => <span key={i} className="snow" style={{ left: `${f.left}%`, animationDuration: `${f.dur}s`, animationDelay: `${f.delay}s`, fontSize: f.size }}>❄</span>)}
      <header className="relative z-10 bg-pine text-cream shadow-lg">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <a href={authed ? "#/dashboard" : "#/"} className="font-display text-lg font-bold sm:text-xl">🎁 Secret Santa</a>
          <div className="flex items-center gap-2 text-sm">
            {authed ? (<>
              <a className="rounded-full px-3 py-1.5 hover:bg-white/10" href="#/dashboard">Dashboard</a>
              <a className="rounded-full px-3 py-1.5 hover:bg-white/10" href="#/profile">Profile</a>
              <button className="btn-gold !px-4 !py-1.5" onClick={logout}>Log out</button>
            </>) : (<>
              <a className="rounded-full px-3 py-1.5 hover:bg-white/10" href="#/login">Log in</a>
              <a className="btn-gold !px-4 !py-1.5" href="#/register">Sign up</a>
            </>)}
          </div>
        </nav>
      </header>
      <main className="relative z-10 mx-auto max-w-5xl px-4 py-8">{children}</main>
      <footer className="relative z-10 pb-8 text-center text-xs text-pine/60">Made for Winter Hacks 2026 · Assignments stay secret until you open your gift tag</footer>
    </div>
  );
}

// ---------- landing ----------
function Landing() {
  const feats = [
    ["🎲", "Fair, random draw", "Everyone gets exactly one recipient. No self-picks, no duplicates, and reciprocal pairs avoided."],
    ["🚫", "Restricted pairings", "Partners or roommates? Make sure certain people never draw each other."],
    ["🤫", "Truly private", "Not even the organizer can see who got whom. You only ever see your own recipient."],
    ["📝", "Private wishlists", "Add gift ideas with links. Only your Secret Santa can see them."],
    ["🔁", "Late dropouts", "Someone bails? We re-draw only what is needed and keep everyone else's match."],
    ["📅", "Budgets & dates", "Set a spending limit and exchange date so nobody overspends."],
  ];
  return (
    <div>
      <section className="rise py-10 text-center">
        <p className="mb-3 text-sm font-semibold uppercase tracking-widest text-gold">Winter Hacks 2026</p>
        <h1 className="mx-auto max-w-3xl text-4xl font-bold leading-tight sm:text-6xl">Gift exchanges, <span className="text-crimson">beautifully sorted.</span></h1>
        <p className="mx-auto mt-5 max-w-xl text-lg text-pine/80">Create an event, invite friends with a code, add restrictions, and let us handle the draw, privately and fairly.</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {session.token
            ? <a href="#/dashboard" className="btn-red !px-8 !py-3">Open my dashboard</a>
            : <><a href="#/register" className="btn-red !px-8 !py-3">Get started free</a><a href="#/login" className="btn-ghost !px-8 !py-3">I have an account</a></>}
        </div>
      </section>
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {feats.map(([i, t, d], n) => (
          <div key={t} className="card rise" style={{ animationDelay: `${n * 80}ms` }}>
            <div className="text-3xl">{i}</div><h3 className="mt-2 text-lg font-bold">{t}</h3><p className="mt-1 text-sm text-pine/75">{d}</p>
          </div>
        ))}
      </section>
    </div>
  );
}

// ---------- auth ----------
function AuthPage({ mode }: { mode: "login" | "register" }) {
  const [f, setF] = useState({ name: "", email: "", password: "" });
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const reg = mode === "register";
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const r = await api(reg ? "/auth/register" : "/auth/login", "POST", reg ? f : { email: f.email, password: f.password });
      session.set(r.token); go("/dashboard");
    } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="card rise mx-auto mt-6 max-w-md space-y-4">
      <h1 className="text-3xl font-bold">{reg ? "Create your account" : "Welcome back"}</h1>
      {reg && <div><label className="label">Name</label><input className="input" required maxLength={60} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>}
      <div><label className="label">Email</label><input className="input" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
      <div><label className="label">Password</label><input className="input" type="password" required minLength={reg ? 8 : 1} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        {reg && <p className="mt-1 text-xs text-pine/60">At least 8 characters with a letter and a number.</p>}</div>
      <Notice msg={err} />
      <button className="btn-red w-full" disabled={busy}>{busy ? "Please wait…" : reg ? "Sign up" : "Log in"}</button>
      <p className="text-center text-sm">{reg ? <>Already registered? <a className="font-semibold text-crimson" href="#/login">Log in</a></> : <>New here? <a className="font-semibold text-crimson" href="#/register">Create an account</a></>}</p>
    </form>
  );
}

// ---------- dashboard ----------
function Dashboard() {
  const { data, error, reload } = useLoad(() => api("/events"));
  const [creating, setCreating] = useState(false);
  const [f, setF] = useState({ name: "", description: "", budget: "25", exchangeDate: "" });
  const [code, setCode] = useState(""); const [msg, setMsg] = useState("");
  const create = async (e: FormEvent) => {
    e.preventDefault(); setMsg("");
    try { const r = await api("/events", "POST", { ...f, budget: Number(f.budget) }); go(`/events/${r.event.id}`); } catch (x: any) { setMsg(x.message); }
  };
  const join = async (e: FormEvent) => {
    e.preventDefault(); setMsg("");
    try { const r = await api("/events/join", "POST", { code }); go(`/events/${r.event.id}`); } catch (x: any) { setMsg(x.message); }
  };
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-3xl font-bold">Your events</h1>
        <button className="btn-red" onClick={() => setCreating(!creating)}>{creating ? "Cancel" : "+ New event"}</button>
      </div>
      <Notice msg={msg || error} />
      {creating && (
        <form onSubmit={create} className="card rise grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2"><label className="label">Event name</label><input className="input" required maxLength={80} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Family Christmas 2026" /></div>
          <div><label className="label">Budget per gift ($)</label><input className="input" type="number" min={1} max={10000} required value={f.budget} onChange={(e) => setF({ ...f, budget: e.target.value })} /></div>
          <div><label className="label">Exchange date</label><input className="input" type="date" min={today()} required value={f.exchangeDate} onChange={(e) => setF({ ...f, exchangeDate: e.target.value })} /></div>
          <div className="sm:col-span-2"><label className="label">Description (optional)</label><textarea className="input" rows={2} maxLength={500} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
          <div className="sm:col-span-2"><button className="btn-green">Create event</button></div>
        </form>
      )}
      <form onSubmit={join} className="card flex flex-wrap items-end gap-3">
        <div className="min-w-[200px] flex-1"><label className="label">Have an invitation code?</label><input className="input uppercase tracking-widest" maxLength={12} value={code} onChange={(e) => setCode(e.target.value)} placeholder="ABC123" required /></div>
        <button className="btn-gold">Join event</button>
      </form>
      {data && data.events.length === 0 && <div className="card text-center text-pine/70">No events yet. Create one or join with a code. 🎄</div>}
      <div className="grid gap-4 sm:grid-cols-2">
        {data?.events.map((e: any, i: number) => (
          <a key={e.id} href={`#/events/${e.id}`} className="card rise block transition hover:-translate-y-1 hover:shadow-xl" style={{ animationDelay: `${i * 60}ms` }}>
            <div className="flex items-start justify-between gap-2"><h3 className="text-xl font-bold">{e.name}</h3><Status s={e.status} /></div>
            <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
              <dt className="text-pine/60">Budget</dt><dd className="font-semibold">{money(e.budget)}</dd>
              <dt className="text-pine/60">Date</dt><dd className="font-semibold">{fmtDate(e.exchangeDate)}</dd>
              <dt className="text-pine/60">Participants</dt><dd className="font-semibold">{e.participantCount}</dd>
              <dt className="text-pine/60">Assignments</dt><dd className="font-semibold capitalize">{e.assignmentStatus}</dd>
              <dt className="text-pine/60">Invite code</dt><dd className="font-mono font-semibold tracking-widest text-crimson">{e.code}</dd>
            </dl>
            <p className="mt-3 text-xs text-pine/60">{e.isOrganizer ? "You organize this event" : "You are a participant"}</p>
          </a>
        ))}
      </div>
    </div>
  );
}

// ---------- event page ----------
function EventPage({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api(`/events/${id}`), [id]);
  const [pair, setPair] = useState({ a: "", b: "" });
  const [msg, setMsg] = useState(""); const [err, setErr] = useState(""); const [copied, setCopied] = useState(false);
  const run = async (fn: () => Promise<any>, ok?: (r: any) => string) => {
    setMsg(""); setErr("");
    try { const r = await fn(); if (ok) setMsg(ok(r)); reload(); return r; } catch (x: any) { setErr(x.message); }
  };
  if (error) return <div className="space-y-4"><Notice msg={error} /><a className="btn-ghost" href="#/dashboard">← Back</a></div>;
  if (!data) return <p className="text-center text-pine/60">Loading…</p>;
  const { event, participants, restrictions = [] } = data;
  const me = JSON.parse(atob(session.token!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub;
  const isOrg = event.isOrganizer, open = event.status === "open";
  const copy = async () => { try { await navigator.clipboard.writeText(event.code); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { setErr("Copy failed; select the code manually"); } };
  const leave = (uid: string, self: boolean) => {
    if (!confirm(self ? "Withdraw from this event?" : "Remove this participant?")) return;
    run(() => api(`/events/${id}/participants/${uid}`, "DELETE"), (r) => {
      if (self) { go("/dashboard"); return ""; }
      return r.reassigned ? `Removed. Reassigned safely: ${r.preserved} assignments kept, ${r.changed} changed.` : r.drawReset ? "Removed. Too few people remain, so the draw was reset." : "Participant removed.";
    });
  };
  return (
    <div className="space-y-6">
      <a href="#/dashboard" className="text-sm font-semibold text-crimson">← All events</a>
      <div className="card rise">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h1 className="text-3xl font-bold">{event.name}</h1>{event.description && <p className="mt-1 text-pine/75">{event.description}</p>}</div>
          <Status s={event.status} />
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl bg-cream p-3"><p className="label">Budget</p><p className="text-xl font-bold">{money(event.budget)}</p></div>
          <div className="rounded-xl bg-cream p-3"><p className="label">Exchange date</p><p className="text-xl font-bold">{fmtDate(event.exchangeDate)}</p></div>
          <div className="rounded-xl bg-cream p-3"><p className="label">Invitation code</p><p className="flex items-center justify-between gap-2"><span className="font-mono text-xl font-bold tracking-widest text-crimson">{event.code}</span><button className="btn-ghost !px-3 !py-1" onClick={copy}>{copied ? "Copied ✓" : "Copy"}</button></p></div>
        </div>
        <div className="mt-4 flex flex-wrap gap-3">
          <a className="btn-green" href={`#/events/${id}/wishlist`}>📝 My wishlist</a>
          {open ? <button className="btn-gold" disabled title="Available after the draw">🎁 Reveal my recipient</button> : <a className="btn-red" href={`#/events/${id}/reveal`}>🎁 Reveal my recipient</a>}
          {!isOrg && event.status !== "completed" && <button className="btn-ghost" onClick={() => leave(me, true)}>Withdraw</button>}
        </div>
      </div>
      <Notice msg={err} /><Notice msg={msg} kind="ok" />
      <div className="card rise">
        <h2 className="text-xl font-bold">Participants ({participants.length})</h2>
        <ul className="mt-3 divide-y divide-pine/10">
          {participants.map((p: any) => (
            <li key={p.id} className="flex items-center justify-between py-2">
              <span>{p.name} {p.isOrganizer && <span className="badge ml-1 bg-gold/30 text-pine-dark">Organizer</span>} {p.id === me && <span className="text-xs text-pine/50">(you)</span>}</span>
              {isOrg && !p.isOrganizer && event.status !== "completed" && <button className="text-sm font-semibold text-crimson hover:underline" onClick={() => leave(p.id, false)}>Remove</button>}
            </li>
          ))}
        </ul>
      </div>
      {isOrg && (
        <div className="card rise space-y-5">
          <h2 className="text-xl font-bold">Organizer tools</h2>
          <div>
            <h3 className="font-bold">Restricted pairings</h3>
            <p className="text-sm text-pine/70">Two people on a restricted pairing will never be assigned to each other.</p>
            {open && (
              <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); run(() => api(`/events/${id}/restrictions`, "POST", pair), () => "Restriction added.").then((r) => r && setPair({ a: "", b: "" })); }}>
                {(["a", "b"] as const).map((k) => (
                  <select key={k} required className="input !w-auto min-w-[160px]" value={pair[k]} onChange={(e) => setPair({ ...pair, [k]: e.target.value })}>
                    <option value="">{k === "a" ? "Person 1" : "Person 2"}</option>
                    {participants.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                ))}
                <button className="btn-green">Add restriction</button>
              </form>
            )}
            <ul className="mt-3 space-y-1">
              {restrictions.length === 0 && <li className="text-sm text-pine/60">No restrictions.</li>}
              {restrictions.map((r: any) => (
                <li key={r.a + r.b} className="flex items-center justify-between rounded-lg bg-cream px-3 py-2 text-sm"><span>{r.aName} ↔ {r.bName}</span>
                  <button className="font-semibold text-crimson hover:underline" onClick={() => run(() => api(`/events/${id}/restrictions/${r.a}_${r.b}`, "DELETE"), () => "Restriction removed.")}>Remove</button></li>
              ))}
            </ul>
          </div>
          <div className="flex flex-wrap gap-3 border-t border-pine/10 pt-4">
            {open && <button className="btn-red" disabled={participants.length < 3} onClick={() => confirm("Run the draw? Participants will be locked in.") && run(() => api(`/events/${id}/draw`, "POST"), (r) => `Draw complete: ${r.assigned} assignments made privately.`)}>🎲 Draw names</button>}
            {open && participants.length < 3 && <span className="self-center text-sm text-pine/60">Need at least 3 participants.</span>}
            {event.status === "drawn" && <button className="btn-gold" onClick={() => run(() => api(`/events/${id}/status`, "POST", { status: "completed" }), () => "Event marked completed.")}>Mark completed</button>}
            <button className="btn-ghost !border-crimson/40 !text-crimson" onClick={() => confirm("Delete this event permanently?") && run(() => api(`/events/${id}`, "DELETE")).then((r) => r && go("/dashboard"))}>Delete event</button>
          </div>
        </div>
      )}
    </div>
  );
}

// ---------- wishlist ----------
function Wishlist({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api(`/events/${id}/wishlist`), [id]);
  const [f, setF] = useState({ title: "", description: "", url: "" });
  const [edit, setEdit] = useState<any>(null); const [err, setErr] = useState("");
  const act = async (fn: () => Promise<any>) => { setErr(""); try { await fn(); reload(); return true; } catch (x: any) { setErr(x.message); return false; } };
  return (
    <div className="space-y-6">
      <a href={`#/events/${id}`} className="text-sm font-semibold text-crimson">← Back to event</a>
      <h1 className="text-3xl font-bold">My wishlist</h1>
      <p className="text-pine/75">Only the person who drew your name can see these ideas.</p>
      <form className="card rise space-y-3" onSubmit={async (e) => { e.preventDefault(); (await act(() => api(`/events/${id}/wishlist`, "POST", f))) && setF({ title: "", description: "", url: "" }); }}>
        <div><label className="label">Gift idea</label><input className="input" required maxLength={100} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
        <div><label className="label">Description (optional)</label><textarea className="input" rows={2} maxLength={500} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
        <div><label className="label">Link (optional)</label><input className="input" type="url" placeholder="https://" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></div>
        <button className="btn-green">Add idea</button>
      </form>
      <Notice msg={err || error} />
      {data?.wishlist.length === 0 && <div className="card text-center text-pine/70">Nothing yet. Add your first idea above.</div>}
      <ul className="space-y-3">
        {data?.wishlist.map((w: any) => (
          <li key={w.id} className="card rise">
            {edit?.id === w.id ? (
              <form className="space-y-3" onSubmit={async (e) => { e.preventDefault(); (await act(() => api(`/events/${id}/wishlist/${w.id}`, "PUT", edit))) && setEdit(null); }}>
                <input className="input" required maxLength={100} value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} />
                <textarea className="input" rows={2} maxLength={500} value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} />
                <input className="input" type="url" placeholder="https://" value={edit.url} onChange={(e) => setEdit({ ...edit, url: e.target.value })} />
                <div className="flex gap-2"><button className="btn-green">Save</button><button type="button" className="btn-ghost" onClick={() => setEdit(null)}>Cancel</button></div>
              </form>
            ) : (
              <div className="flex items-start justify-between gap-3">
                <div><h3 className="text-lg font-bold">{w.title}</h3>{w.description && <p className="text-sm text-pine/75">{w.description}</p>}
                  {w.url && <a className="text-sm font-semibold text-crimson underline" href={w.url} target="_blank" rel="noopener noreferrer">View link ↗</a>}</div>
                <div className="flex shrink-0 gap-2"><button className="btn-ghost !px-3 !py-1" onClick={() => setEdit({ ...w })}>Edit</button>
                  <button className="btn-ghost !border-crimson/40 !px-3 !py-1 !text-crimson" onClick={() => confirm("Delete this idea?") && act(() => api(`/events/${id}/wishlist/${w.id}`, "DELETE"))}>Delete</button></div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------- reveal ----------
function Reveal({ id }: { id: string }) {
  const { data, error } = useLoad(() => api(`/events/${id}/assignment`), [id]);
  const [open, setOpen] = useState(false);
  return (
    <div className="mx-auto max-w-xl space-y-6">
      <a href={`#/events/${id}`} className="text-sm font-semibold text-crimson">← Back to event</a>
      <Notice msg={error} />
      {data && (
        <div className="card rise text-center">
          {!open ? (<>
            <div className="text-7xl">🎁</div>
            <h1 className="mt-3 text-3xl font-bold">Your Secret Santa assignment</h1>
            <p className="mt-2 text-pine/70">Make sure nobody is looking over your shoulder.</p>
            <button className="btn-red mt-6 !px-8 !py-3" onClick={() => setOpen(true)}>Open my gift tag</button>
          </>) : (
            <div className="unwrap">
              <p className="text-sm font-semibold uppercase tracking-widest text-gold">You are Secret Santa for</p>
              <h1 className="my-3 text-5xl font-bold text-crimson">{data.recipient.name}</h1>
              <p className="text-pine/75">Budget {money(data.budget)} · Exchange on {fmtDate(data.exchangeDate)}</p>
              <div className="mt-6 rounded-2xl bg-cream p-4 text-left">
                <h2 className="font-bold">Their wishlist</h2>
                {data.wishlist.length === 0 && <p className="text-sm text-pine/60">They have not added any ideas yet. Check back later!</p>}
                <ul className="mt-2 space-y-3">
                  {data.wishlist.map((w: any) => (
                    <li key={w.id}><p className="font-semibold">{w.title}</p>{w.description && <p className="text-sm text-pine/75">{w.description}</p>}
                      {w.url && <a className="text-sm font-semibold text-crimson underline" href={w.url} target="_blank" rel="noopener noreferrer">View link ↗</a>}</li>
                  ))}
                </ul>
              </div>
              <button className="btn-ghost mt-6" onClick={() => setOpen(false)}>Hide</button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ---------- profile ----------
function Profile() {
  const { data, error, reload } = useLoad(() => api("/me"));
  const [name, setName] = useState(""); const [pw, setPw] = useState({ currentPassword: "", newPassword: "" });
  const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { if (data) setName(data.user.name); }, [data]);
  const save = async (body: any, ok: string) => { setMsg(""); setErr(""); try { await api("/me", "PUT", body); setMsg(ok); reload(); return true; } catch (x: any) { setErr(x.message); return false; } };
  return (
    <div className="mx-auto max-w-md space-y-6">
      <h1 className="text-3xl font-bold">Your profile</h1>
      <Notice msg={error || err} /><Notice msg={msg} kind="ok" />
      <form className="card rise space-y-3" onSubmit={(e) => { e.preventDefault(); save({ name }, "Profile updated."); }}>
        <div><label className="label">Email</label><input className="input opacity-70" disabled value={data?.user.email ?? ""} /></div>
        <div><label className="label">Display name</label><input className="input" required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} /></div>
        <button className="btn-green">Save name</button>
      </form>
      <form className="card rise space-y-3" onSubmit={async (e) => { e.preventDefault(); (await save(pw, "Password changed.")) && setPw({ currentPassword: "", newPassword: "" }); }}>
        <h2 className="text-lg font-bold">Change password</h2>
        <input className="input" type="password" required placeholder="Current password" value={pw.currentPassword} onChange={(e) => setPw({ ...pw, currentPassword: e.target.value })} />
        <input className="input" type="password" required minLength={8} placeholder="New password (8+ chars, letter and number)" value={pw.newPassword} onChange={(e) => setPw({ ...pw, newPassword: e.target.value })} />
        <button className="btn-gold">Update password</button>
      </form>
      <button className="btn-ghost w-full" onClick={logout}>Log out</button>
    </div>
  );
}

// ---------- app ----------
export default function App() {
  const path = useHash();
  const authed = !!session.token;
  const seg = path.split("/").filter(Boolean);
  let page: ReactNode;
  if (path === "/") page = <Landing />;
  else if (path === "/login" || path === "/register") page = authed ? (go("/dashboard"), null) : <AuthPage mode={path.slice(1) as any} />;
  else if (!authed) { go("/login"); page = null; }
  else if (path === "/dashboard") page = <Dashboard />;
  else if (path === "/profile") page = <Profile />;
  else if (seg[0] === "events" && seg.length === 2) page = <EventPage key={seg[1]} id={seg[1]} />;
  else if (seg[0] === "events" && seg[2] === "wishlist") page = <Wishlist id={seg[1]} />;
  else if (seg[0] === "events" && seg[2] === "reveal") page = <Reveal id={seg[1]} />;
  else page = <div className="card text-center">Page not found. <a className="font-semibold text-crimson" href="#/">Go home</a></div>;
  return <Layout>{page}</Layout>;
}
