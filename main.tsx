import { useState as use, useEffect } from "react";
import {
  useQuery,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import {
  Moon,
  Sun,
  Plus,
  Download,
  ChevronRight,
  Database,
} from "lucide-react";
import {
  type Row,
  paths,
  icons,
  pages,
  go,
  fetchJSON,
  setLocale,
} from "./ui/shared";
import { Workspace } from "./ui/Workspace";
import { createRoot } from "react-dom/client";
import "./app.css";
const qc = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
function App() {
  const [hash, route] = use(location.hash),
    [space, spaceSet] = use(localStorage.space || "mine"),
    [dark, theme] = use(localStorage.dark === "true"),
    [busy, wait] = use(false),
    [error, fail] = use(""),
    [last, remember] = use("");
  useEffect(() => {
    window.onhashchange = () => route(location.hash);
  }, []);
  const [path, id = "", filter = ""] = hash
      .split("?")[0]
      .slice(1)
      .split("/")
      .map(decodeURIComponent),
    i = Math.max(0, paths.indexOf(path)),
    api = "/api/v1/" + space + "/";
  const query = useQuery<Row>({
    queryKey: [space, i, [2, 6].includes(i) ? id : ""],
    queryFn: () =>
      fetchJSON(
        api + "state?" + new URLSearchParams({ view: paths[i], item: id }),
      ),
    refetchInterval: (q) =>
      q.state.data?.jobs.some((j: Row) =>
        ["В очереди", "В работе"].includes(j.status),
      )
        ? 1200
        : false,
  });
  const d = query.data;
  setLocale(d?.settings.locale || "ru-RU");
  async function send(action: string, p: Row = {}, target = space) {
    if (busy) return false;
    wait(true);
    fail("");
    try {
      await fetchJSON("/api/v1/" + target + "/" + action, p);
      await qc.invalidateQueries({ queryKey: [target] });
      return true;
    } catch (e) {
      fail(String(e));
      return false;
    } finally {
      wait(false);
    }
  }
  function change(s: string) {
    localStorage.space = s;
    spaceSet(s);
    remember("");
    go(0);
  }
  function toggle() {
    theme(!dark);
    localStorage.dark = !dark;
  }
  const offers: Row[] = d?.offers.filter((x: Row) => x.active) || [],
    todo = d?.counts["Проверка"] || 0,
    jobs: Row[] = d?.jobs || [];
  const context = {
    d: d!,
    offers,
    todo,
    id,
    filter,
    api,
    send,
    busy,
    last,
    remember,
    i,
    space,
    change,
    toggle,
  };
  return (
    <div className={dark ? "shell dark" : "shell"}>
      <aside>
        <strong className="logo">
          <svg width="35" height="34" viewBox="0 0 36 34">
            <path fill="currentColor" d="M1 4h15l14 14-13 13L1 15Z" />
            <path
              fill="var(--blue)"
              stroke="var(--panel)"
              strokeWidth="2"
              d="M15 2h13l7 8v7L21 31 8 18Z"
            />
            <circle fill="white" cx="25" cy="10" r="2.6" />
          </svg>
          TwinTag
        </strong>
        <nav>
          {pages.map((name, j) => {
            const Icon = icons[j];
            return (
              <a key={j} className={j === i ? "on" : ""} href={"#" + paths[j]}>
                <Icon />
                {name}
                {j === 4 && !!todo && <b>{todo}</b>}
              </a>
            );
          })}
        </nav>
        <small>Локально · TwinTag</small>
      </aside>
      <main>
        <header>
          <Database />
          <select value={space} onChange={(e) => change(e.target.value)}>
            <option value="mine">Мои данные</option>
            <option value="demo">Демо</option>
          </select>
          <ChevronRight />
          {pages[i]}
          <span className="push" />
          {space === "demo" && <small>Синтетические данные</small>}
          <button aria-label="Тема" onClick={() => toggle()}>
            {dark ? <Sun /> : <Moon />}
          </button>
        </header>
        <article>
          <div className="bar heading">
            <h1>{pages[i]}</h1>
            <span className="push" />
            {d && i !== 1 && (
              <a className="button" href={api + "export"}>
                <Download /> Excel
              </a>
            )}
            {i !== 1 && i !== 4 && (
              <button className="primary" onClick={() => go(1)}>
                <Plus />
                Импорт
              </button>
            )}
          </div>
          {(error || query.error) && (
            <section className="warn">
              {error || String(query.error)}{" "}
              <button
                onClick={() => {
                  fail("");
                  query.refetch();
                }}
              >
                Обновить
              </button>
            </section>
          )}
          {jobs.slice(0, i === 1 ? 10 : 1).map((j) =>
            j.status === "Готово" && i !== 1 ? null : (
              <div className="notice" key={j.id}>
                {
                  (
                    {
                      preview: "Проверка файла",
                      import: "Импорт",
                      match: "Поиск",
                      train: "Обучение",
                      demo: "Демо",
                    } as Row
                  )[j.kind]
                }{" "}
                · {j.status} {j.progress}{" "}
                {j.status === "Ошибка" && (
                  <button onClick={() => send("retry", j)}>Повторить</button>
                )}
              </div>
            ),
          )}
          {!d ? (
            query.isLoading && "Загружаем данные…"
          ) : (
            <Workspace key={space + i + filter} {...context} />
          )}
        </article>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={qc}>
    <App />
  </QueryClientProvider>,
);
