import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  CircleStop,
  Clock3,
  Download,
  FileDiff,
  Fingerprint,
  Layers,
  ListChecks,
  LogOut,
  Plus,
  Search,
  Terminal,
  X,
  XCircle,
} from "lucide-react";
import {
  Control,
  active,
  recipes,
  type Recipe,
  type Overview,
  type Task,
  type Detail,
} from "./api";
import "./style.css";

function Brand() {
  return (
    <strong className="brand">
      <Layers size={27} strokeWidth={2.4} /> PRPRDK
    </strong>
  );
}

function Signal() {
  return (
    <svg className="signal" viewBox="0 -45 800 525" aria-hidden="true">
      <defs>
        <linearGradient id="gradient">
          <stop stopColor="#3358e5" />
          <stop offset=".55" stopColor="#72e6ff" />
          <stop offset="1" stopColor="#7061fc" />
        </linearGradient>
      </defs>
      {Array.from({ length: 44 }, (_, i) => {
        const points = Array.from({ length: 161 }, (_, j) => {
          const x = j * 5;
          const y =
            260 +
            i * 2.6 +
            Math.sin(j / 17 + i / 15) * 52 -
            Math.exp(-(((x - 415 - i * 4) / 125) ** 2)) * 210 +
            30 * Math.sin(j / 14 - i / 18);
          return x + "," + y;
        });
        return (
          <polyline
            key={i}
            fill="none"
            stroke="url(#gradient)"
            opacity={0.35 + i / 80}
            points={points.join(" ")}
          />
        );
      })}
    </svg>
  );
}

function Login({
  connect,
}: {
  connect: (api: Control, data: Overview) => void;
}) {
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  async function enter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const api = new Control(
      String(new FormData(e.currentTarget).get("key")).trim(),
    );
    setWaiting(true);
    try {
      connect(api, await api.overview());
    } catch (err) {
      setError((err as Error).message);
      setWaiting(false);
    }
  }
  return (
    <main className="login">
      <div className="art">
        <Brand />
        <Signal />
        <div className="caption">
          <small>DEVELOPER WORKSPACE</small>
          <h1>Control plane</h1>
          <p>Run tasks, follow live output and review changes.</p>
        </div>
      </div>
      <form onSubmit={enter}>
        <Fingerprint className="finger" size={38} />
        <h2>Sign in</h2>
        <p>Use the access key for your workspace.</p>
        <label>
          Access key
          <input
            type="password"
            name="key"
            required
            placeholder="Enter access key"
            autoComplete="off"
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={waiting}>
          {waiting ? "Connecting…" : "Open workspace"}
          <ArrowRight size={17} />
        </button>
      </form>
    </main>
  );
}

function NewTask({
  api,
  close,
  created,
}: {
  api: Control;
  close: () => void;
  created: (task: Task) => void;
}) {
  const [recipe, setRecipe] = useState<Recipe>("format-json");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setBusy(true);
    try {
      created(
        await api.create(
          String(data.get("title")),
          recipe,
          String(data.get("source") ?? ""),
        ),
      );
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={(el) => {
        if (el && !el.open) el.showModal();
      }}
      onCancel={close}
      aria-label="New task"
    >
      <form onSubmit={submit}>
        <div className="row">
          <h2>New task</h2>
          <button type="button" aria-label="Close" onClick={close}>
            <X size={17} />
          </button>
        </div>
        <label>
          Task title
          <input
            name="title"
            maxLength={200}
            autoFocus
            required
            placeholder="Name this run"
          />
        </label>
        <label>
          Operation
          <select
            value={recipe}
            onChange={(e) => setRecipe(e.target.value as Recipe)}
          >
            {Object.entries(recipes).map(([key, title]) => (
              <option key={key} value={key}>
                {title}
              </option>
            ))}
          </select>
        </label>
        {recipe === "format-json" ? (
          <label>
            input.json
            <textarea
              name="source"
              required
              maxLength={8192}
              defaultValue={'{"retries":3,"enabled":true}'}
            />
          </label>
        ) : (
          <p>
            {recipe === "sandbox-id"
              ? "Verify the sandbox runs as an unprivileged user."
              : "Start a timed sandbox task to test cancellation."}
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          Run task <ArrowRight size={16} />
        </button>
      </form>
    </dialog>
  );
}

function Badge({ status }: { status: Task["status"] }) {
  return <span className={"badge " + status}>{status}</span>;
}
const time = (date: string) =>
  new Date(date).toLocaleTimeString([], { hour12: false });
const tabs = { Terminal, "Git diff": FileDiff, "Test report": ListChecks };

function Inspector({
  id,
  api,
  refresh,
}: {
  id: string;
  api: Control;
  refresh: () => void;
}) {
  const [task, setTask] = useState<Detail>();
  const [tab, setTab] = useState<keyof typeof tabs>("Terminal");
  const [error, setError] = useState("");
  const [revision, reload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    async function follow() {
      const initial = await api.detail(id);
      if (signal.aborted) return;
      setTask(initial);
      if (active(initial.status)) {
        await api.watch(id, signal, (status, events) =>
          setTask({ ...initial, status, events }),
        );
        const result = await api.detail(id);
        if (!signal.aborted) {
          setTask(result);
          refresh();
        }
      }
    }
    follow().catch((err) => {
      if (!signal.aborted) setError(err.message);
    });
    return () => controller.abort();
  }, [id, api, revision, refresh]);
  return (
    <section className="panel detail">
      {error && (
        <p role="alert">
          {error}{" "}
          <button
            onClick={() => {
              setError("");
              reload(revision + 1);
            }}
          >
            Retry
          </button>
        </p>
      )}
      {task && (
        <>
          <div className="head">
            <div className="row">
              <small>
                {recipes[task.recipe]} · {id.slice(0, 8)}
              </small>
              {active(task.status) && (
                <button
                  disabled={task.status === "cancelling"}
                  onClick={() =>
                    api.cancel(id).catch((err) => setError(err.message))
                  }
                >
                  <CircleStop size={15} />
                  Cancel
                </button>
              )}
            </div>
            <h2>{task.title}</h2>
            <Badge status={task.status} />
          </div>
          <nav>
            {(Object.keys(tabs) as (keyof typeof tabs)[]).map((name) => {
              const Icon = tabs[name];
              return (
                <button
                  key={name}
                  aria-pressed={tab === name}
                  onClick={() => setTab(name)}
                >
                  <Icon size={16} />
                  {name}
                </button>
              );
            })}
          </nav>
          <div className="output">
            {tab === "Terminal" &&
              task.events.map((line, i) => (
                <div key={i} className={"log " + line.stream}>
                  <time>{time(line.at)}</time>
                  <span>{line.message}</span>
                </div>
              ))}
            {tab === "Git diff" &&
              (task.patch ? (
                <>
                  <a
                    download="input.patch"
                    href={
                      "data:text/plain;charset=utf-8," +
                      encodeURIComponent(task.patch)
                    }
                  >
                    <Download size={14} /> Download patch
                  </a>
                  {task.patch.split("\n").map((line, i) => (
                    <div
                      className={
                        line.startsWith("+")
                          ? "add"
                          : line.startsWith("-")
                            ? "del"
                            : ""
                      }
                      key={i}
                    >
                      {line}
                    </div>
                  ))}
                </>
              ) : (
                <p>No file changes for this task.</p>
              ))}
            {tab === "Test report" &&
              (task.checks.length ? (
                task.checks.map((c, i) => (
                  <div
                    key={i}
                    className={"check " + (c.passed ? "passed" : "failed")}
                  >
                    {c.passed ? <CheckCircle2 /> : <XCircle />}
                    {c.name}
                  </div>
                ))
              ) : (
                <p>No checks reported yet.</p>
              ))}
          </div>
        </>
      )}
    </section>
  );
}

function Workspace({
  api,
  initial,
  logout,
}: {
  api: Control;
  initial: Overview;
  logout: () => void;
}) {
  const [data, setData] = useState(initial);
  const [query, search] = useState("");
  const [selected, select] = useState(initial.tasks[0]?.id);
  const [creating, create] = useState(false);
  const [error, setError] = useState("");
  const [version, update] = useState(0);
  const refresh = useCallback(() => update((n) => n + 1), []);
  useEffect(() => {
    let stale = false;
    async function sync() {
      try {
        const next = await api.overview();
        if (!stale) {
          setData(next);
          setError("");
          select((old) => old ?? next.tasks[0]?.id);
        }
      } catch (err) {
        if (!stale) setError((err as Error).message);
      }
    }
    sync();
    const timer = setInterval(sync, 3500);
    return () => {
      stale = true;
      clearInterval(timer);
    };
  }, [api, version]);
  const counts = data.counts;
  const stats = [
    { label: "Queued", value: counts.pending, Icon: Clock3 },
    {
      label: "In progress",
      value: (counts.running ?? 0) + (counts.cancelling ?? 0),
      Icon: Activity,
    },
    { label: "Passed", value: counts.passed, Icon: CheckCircle2 },
    { label: "Failed", value: counts.failed, Icon: XCircle },
    { label: "Cancelled", value: counts.cancelled, Icon: CircleStop },
  ];
  const tasks = data.tasks.filter((t) =>
    t.title.toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <>
      <header>
        <div className="row wrap">
          <Brand />
          <button onClick={logout} title="Sign out">
            {data.owner}
            <LogOut size={16} />
          </button>
        </div>
      </header>
      <main className="wrap">
        <div className="row title">
          <h1>Task overview</h1>
          <button className="primary" onClick={() => create(true)}>
            <Plus size={18} />
            New task
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        <div className="stats panel">
          {stats.map(({ label, value, Icon }) => (
            <div key={label}>
              <small>
                <Icon size={16} />
                {label}
              </small>
              <strong>{value ?? 0}</strong>
            </div>
          ))}
        </div>
        <div className="grid">
          <section className="panel list">
            <label className="search">
              <Search size={17} />
              <input
                type="search"
                aria-label="Search recent tasks"
                placeholder="Search recent tasks"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            {tasks.map((t) => (
              <button
                key={t.id}
                aria-pressed={selected === t.id}
                onClick={() => select(t.id)}
              >
                <b>{t.title}</b>
                <div className="row">
                  <Badge status={t.status} />
                  <time>
                    {new Date(t.created_at).toLocaleDateString()} ·{" "}
                    {time(t.created_at)}
                  </time>
                </div>
              </button>
            ))}
            {!tasks.length && (
              <p>{query ? "No matching tasks." : "No recent tasks."}</p>
            )}
          </section>
          {selected ? (
            <Inspector
              key={selected}
              id={selected}
              api={api}
              refresh={refresh}
            />
          ) : (
            <section className="panel empty">
              <Terminal size={36} />
              <h2>Ready for your first task</h2>
              <p>Run a JSON formatter or check the sandbox.</p>
              <button onClick={() => create(true)}>Create task</button>
            </section>
          )}
        </div>
      </main>
      {creating && (
        <NewTask
          api={api}
          close={() => create(false)}
          created={(t) => {
            select(t.id);
            create(false);
            search("");
            refresh();
          }}
        />
      )}
    </>
  );
}

function App() {
  const [session, setSession] = useState<{ api: Control; initial: Overview }>();
  return session ? (
    <Workspace {...session} logout={() => setSession(undefined)} />
  ) : (
    <Login connect={(api, initial) => setSession({ api, initial })} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
