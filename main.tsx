import React, { useState as use, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  LayoutDashboard,
  FileUp,
  Boxes,
  GitCompareArrows,
  ListChecks,
  Truck,
  ChartColumn,
  FlaskConical,
  Settings,
  Moon,
  Sun,
  Check,
  X,
  Undo2,
  ArrowRight,
  Plus,
  Download,
  ChevronRight,
  Tag,
  Search,
  Database,
  SkipForward,
  TriangleAlert,
} from "lucide-react";
import "./app.css";
type Row = Record<string, any>;
const pages = [
    "Обзор",
    "Импорт",
    "Каталог",
    "Сопоставление",
    "Проверка",
    "Поставщики",
    "Аналитика",
    "ML Lab",
    "Настройки",
  ],
  icons = [
    LayoutDashboard,
    FileUp,
    Boxes,
    GitCompareArrows,
    ListChecks,
    Truck,
    ChartColumn,
    FlaskConical,
    Settings,
  ],
  paths = [
    "overview",
    "import",
    "catalog",
    "match",
    "review",
    "vendors",
    "prices",
    "lab",
    "settings",
  ];
const qc = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
let locale = "ru-RU";
const money = (n: number, c = "RUB") =>
  n == null
    ? "—"
    : (n / 100).toLocaleString(locale) + " " + (c === "RUB" ? "₽" : c);
const percent = (n: number) =>
  n == null ? "Нет данных" : (100 * n).toFixed(1) + "%";
const score = (n: number) => (n == null ? "—" : Math.round(n * 1000) / 10);
const date = (v: string) => new Date(v).toLocaleDateString(locale);
const statuses = ["Автоматически", "Вручную", "Проверка", "Без пары", "Ошибка"];
function badge(v: string) {
  return <span className={"badge s" + statuses.indexOf(v)}>{v}</span>;
}
function go(i: number, id = "", filter = "") {
  location.hash =
    paths[i] +
    "/" +
    encodeURIComponent(id) +
    "/" +
    encodeURIComponent(filter) +
    (location.hash.split("/")[0].split("?")[0] === "#" + paths[i] &&
    [2, 6].includes(i)
      ? location.hash.match(/\?.*/)?.[0] || ""
      : "");
}
async function fetchJSON(path: string, data?: Row | FormData) {
  const r = await fetch(
    path,
    data
      ? {
          method: "POST",
          ...(data instanceof FormData
            ? { body: data }
            : {
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(data),
              }),
        }
      : {},
  );
  if (!r.ok) throw Error((await r.json()).detail || "Запрос не выполнен");
  return r.json();
}
function Table({
  selected,
  heads,
  rows,
  on,
}: {
  selected?: number;
  heads: string[];
  rows: ReactNode[][];
  on?: (i: number) => void;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {heads.map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={i}
              className={selected === i ? "chosen" : ""}
              tabIndex={on ? 0 : undefined}
              onClick={() => on?.(i)}
              onKeyDown={(e) => e.key === "Enter" && on?.(i)}
            >
              {r.map((v, j) => (
                <td key={j}>{v ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>Нет строк. Измените фильтры или загрузите данные.</p>}
    </div>
  );
}
function Importer({
  d,
  api,
  send,
  vendor,
}: {
  d: Row;
  api: string;
  send: Function;
  vendor: string;
}) {
  const [p, set] = use<Row>({
      role: vendor || d.productCount ? "price" : "catalog",
      vendor,
      date: new Date().toLocaleDateString("sv-SE"),
      full: d.settings.full ?? true,
      currency: d.vendors[vendor]?.currency || d.settings.currency,
      unit: d.vendors[vendor]?.unit || d.settings.unit,
      header: d.vendors[vendor]?.header || d.settings.header || 1,
    }),
    [v, preview] = use<Row>(),
    [sheets, names] = use<string[]>([]),
    [file, choose] = use<File>(),
    [busy, wait] = use(false);
  const edit = (k: string, value: any) => {
    set({
      ...p,
      [k]: value,
      ...(["role", "vendor", "header", "encoding", "sep"].includes(k)
        ? { mapping: undefined }
        : {}),
      ...(k === "vendor" && d.vendors[value]
        ? {
            currency: d.vendors[value].currency || d.settings.currency,
            unit: d.vendors[value].unit || d.settings.unit,
            header: d.vendors[value].header || d.settings.header || 1,
          }
        : {}),
    });
    preview(undefined);
  };
  async function inspect(f = file, params = p) {
    if (!f) return;
    if (f !== file) {
      params = { ...params, sheet: 0, mapping: undefined };
      names([]);
    }
    set(params);
    choose(f);
    wait(true);
    preview(undefined);
    const body = new FormData();
    body.append("file", f);
    body.append("params", JSON.stringify(params));
    try {
      let v = await fetchJSON(api + "preview", body);
      if (v.job) {
        for (;;) {
          await new Promise((resolve) => setTimeout(resolve, 700));
          const t = await fetchJSON(api + "task/" + v.job);
          if (t.status === "Ошибка") throw Error(t.progress);
          if (t.status === "Готово") break;
        }
        v = await fetchJSON(api + "preview/" + v.token);
      }
      names(v.names);
      preview(v);
    } catch (e) {
      alert(e);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <section>
        <h2>1 &nbsp; Источник данных</h2>
        <div className="bar">
          <select
            aria-label="Роль"
            value={p.role}
            onChange={(e) => edit("role", e.target.value)}
          >
            <option value="catalog">Каталог</option>
            <option value="price">Прайс</option>
          </select>
          {p.role === "price" && (
            <>
              <input
                list="vendors"
                placeholder="Поставщик"
                value={p.vendor}
                onChange={(e) => edit("vendor", e.target.value)}
              />
              <datalist id="vendors">
                {Object.keys(d.vendors).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </datalist>
              <input
                type="date"
                value={p.date}
                onChange={(e) => edit("date", e.target.value)}
              />
              <input
                aria-label="Валюта"
                size={5}
                value={p.currency}
                onChange={(e) => edit("currency", e.target.value)}
              />
              <input
                size={4}
                aria-label="Единица"
                value={p.unit}
                onChange={(e) => edit("unit", e.target.value)}
              />{" "}
              ×{" "}
              <input
                aria-label="Упаковка"
                type="number"
                min={1}
                value={p.pack ?? 1}
                onChange={(e) => edit("pack", +e.target.value)}
              />
            </>
          )}
          <select
            value={+p.full}
            onChange={(e) => edit("full", !!+e.target.value)}
          >
            <option value={1}>Полный снимок</option>
            <option value={0}>Обновить часть</option>
          </select>
        </div>
        {!d.productCount && (
          <p>
            Можно взять прайс за основу. Выберите «Каталог», чтобы создать
            карточки по названиям и SKU без предложений.
          </p>
        )}
        <label
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            inspect(e.dataTransfer.files[0]);
          }}
        >
          <FileUp />
          {busy
            ? "Читаем файл…"
            : file?.name || "Перетащите файл или выберите на диске"}
          <input
            type="file"
            accept=".csv,.xls,.xlsx"
            onChange={(e) => inspect(e.target.files?.[0])}
          />{" "}
          CSV · XLS · XLSX до 12 МБ
        </label>
        <div className="bar">
          Заголовок{" "}
          <input
            type="number"
            min="1"
            value={p.header}
            onChange={(e) => edit("header", +e.target.value)}
          />
          <select onChange={(e) => edit("encoding", e.target.value)}>
            <option value="">Кодировка авто</option>
            <option>utf-8-sig</option>
            <option>cp1251</option>
          </select>
          <select onChange={(e) => edit("sep", e.target.value)}>
            <option value="">Разделитель авто</option>
            <option>;</option>
            <option>,</option>
            <option value={"\t"}>Табуляция</option>
          </select>
          {sheets.length > 0 && (
            <select
              value={p.sheet || 0}
              onChange={(e) => {
                let a = { ...p, mapping: undefined, sheet: +e.target.value };
                set(a);
                inspect(file, a);
              }}
            >
              {sheets.map((n: string, i: number) => (
                <option value={i} key={i}>
                  {n}
                </option>
              ))}
            </select>
          )}
          <button disabled={!file || busy} onClick={() => inspect()}>
            Прочитать заново
          </button>
        </div>
      </section>
      {v && (
        <section>
          <h2>2 &nbsp; Столбцы и проверка</h2>
          {v.changed && <p>Заголовки изменились. Проверьте шаблон.</p>}
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {v.head.map((h: string, i: number) => (
                    <th key={i}>
                      {h}
                      <br />
                      <select
                        value={v.mapping[i]}
                        onChange={(e) => {
                          let mapping = [...v.mapping];
                          const index = mapping.indexOf(e.target.value);
                          if (index >= 0 && e.target.value) mapping[index] = "";
                          mapping[i] = e.target.value;
                          inspect(file, { ...p, mapping });
                        }}
                      >
                        <option value="">Пропустить</option>
                        {Object.keys(v.labels)
                          .slice(0, 14)
                          .map((k) => (
                            <option key={k} value={k}>
                              {v.labels[k]}
                            </option>
                          ))}
                      </select>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {v.sample.map((r: string[], i: number) => (
                  <tr key={i}>
                    {r.map((s, j) => (
                      <td key={j}>{s}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Готово {v.rows} · Ошибок {v.errors.length} · Предупреждений{" "}
            {v.warnings.length} {v.encoding} {v.sep}
          </p>
          {!!v.warnings.length && (
            <details>
              <summary>Предупреждения · {v.warnings.length}</summary>
              <div className="scroll">
                {v.warnings.map((w: string, j: number) => (
                  <p key={j}>{w}</p>
                ))}
              </div>
            </details>
          )}
          {p.role === "price" ? (
            <label>
              <input
                type="checkbox"
                checked={p.saveTemplate !== false}
                onChange={(e) =>
                  inspect(file, { ...p, saveTemplate: e.target.checked })
                }
              />
              Сохранить шаблон поставщика
            </label>
          ) : (
            <p>
              В каталог попадут только карточки. Цены и остатки не станут
              предложениями.
            </p>
          )}
          {v.problem && <p className="warn">{v.problem}</p>}
          {!!v.errors.length && (
            <>
              <p>
                Сохраним прежние позиции и добавим только корректные строки.{" "}
                <a href={api + "errors/" + v.token} download="errors.csv">
                  Скачать ошибки
                </a>
              </p>
              <div className="scroll">
                {v.errors.map((e: Row) => (
                  <p key={e.line}>
                    {e.line} · {e.raw.join(" / ")} — {e.reason}
                  </p>
                ))}
              </div>
            </>
          )}
          <button
            className="primary"
            disabled={
              !v.rows ||
              v.errors.some((a: Row) => a.reason.includes("Повтор кода")) ||
              busy ||
              (p.role === "price" && !p.vendor)
            }
            onClick={async () => {
              if (
                p.full &&
                !v.errors.length &&
                d.productCount &&
                !confirm(
                  "Заменить полный снимок? Пропавшие позиции станут неактивными.",
                )
              )
                return;
              if (await send("import", { token: v.token })) preview(undefined);
            }}
          >
            Импортировать · {v.rows}
          </button>
        </section>
      )}
      <section>
        <h2>Примеры файлов</h2>
        <div className="bar">
          {["catalog.csv", "sever.csv", "vektor.csv", "sever.xlsx"].map((k) => (
            <a key={k} download href={"/examples/acceptance/" + k}>
              {k}
            </a>
          ))}
          <a href="/api/v1/samples/demo.zip">Все демопрайсы</a>
        </div>
      </section>
    </>
  );
}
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
  locale = d?.settings.locale || "ru-RU";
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
type Context = {
  d: Row;
  offers: Row[];
  todo: number;
  id: string;
  filter: string;
  api: string;
  send: Function;
  busy: boolean;
  last: string;
  remember: Function;
  i: number;
  space: string;
  change: Function;
  toggle: Function;
};
function Review({
  d,
  api,
  todo,
  id,
  filter,
  send,
  busy,
  remember,
  space,
}: Context) {
  const [q, search] = use(""),
    [choice, pick] = use(
      new URLSearchParams(location.hash.split("?")[1]).get("candidate") || "",
    ),
    [searchPage, jump] = use(0);
  const { data: result, error } = useQuery<Row>({
    queryKey: ["review", space, d.version, id, filter, choice],
    queryFn: () =>
      fetchJSON(
        api +
          "review?" +
          new URLSearchParams({
            item: id,
            mode: filter,

            choice,
          }),
      ),
  });
  const lookup = useQuery<Row>({
    queryKey: ["lookup", space, d.revision, q, searchPage],
    enabled: !!q,
    queryFn: () =>
      fetchJSON(
        api +
          "rows?" +
          new URLSearchParams({
            table: "Каталог",
            q,
            page: String(searchPage),
          }),
      ),
  });
  const queue: Row[] = result?.queue || [],
    x = result?.selected,
    mode = result?.mode || filter;
  const products: Row[] = result?.products || [],
    find = (k: string) => products.find((a) => a.id === k);
  const candidates: Row[] = x?.candidates || [],
    y = find(choice || x?.link || candidates[0]?.id),
    c = candidates.find((a) => a.id === y?.id);
  function open(k: string, m = mode) {
    pick("");
    search("");
    jump(0);

    go(4, k, m);
  }
  useEffect(() => {
    const sync = () => {
      pick(
        new URLSearchParams(location.hash.split("?")[1]).get("candidate") || "",
      );
      search("");
    };
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  async function act(action: string) {
    if (busy) return;
    if (action === "skip") {
      open(result?.next || "");
      return;
    }
    const a = action === "undo" ? result?.undo : x;
    if (!a) return;
    const note =
      action === "yes" &&
      (a.blocked ||
        a.summary?.blocked ||
        !c ||
        c.conflict.length ||
        a.summary?.conflict)
        ? prompt(
            "Возможен конфликт или выбран другой товар. Укажите причину подтверждения",
          )
        : "";
    if (note === null) return;
    if (action === "create" && !confirm("Добавить карточку «" + x.title + "»?"))
      return;
    const previous = location.hash;
    if (
      await send("decide", {
        action,
        key: a.key,
        id: y?.id,
        version: a.version,
        note,
        request: crypto.randomUUID(),
      })
    ) {
      remember(action === "undo" ? "" : a.key);
      if (location.hash === previous)
        open(
          action === "undo"
            ? a.key
            : action === "no" && result?.next === a.key
              ? a.key
              : result?.next === a.key
                ? ""
                : result?.next || "",
          action === "undo" ? filter : mode,
        );
    }
  }
  useEffect(() => {
    const handle = (e: KeyboardEvent) => {
      if (
        e.repeat ||
        busy ||
        !x ||
        (e.target as HTMLElement).closest("input,select,button,textarea") ||
        e.ctrlKey ||
        e.altKey
      )
        return;
      if (e.code === "Enter" && y) act("yes");
      if (e.code === "KeyS") act("skip");
      if (e.code === "KeyR" && y) act("no");
    };
    document.addEventListener("keydown", handle);
    return () => document.removeEventListener("keydown", handle);
  });
  if (error)
    return (
      <section>
        {String(error)} <button onClick={() => go(4)}>Открыть очередь</button>
      </section>
    );
  if (!result) return <p>Загружаем варианты…</p>;
  return (
    <>
      <div className="bar">
        <select
          value={mode}
          onChange={(e) => {
            open("", e.target.value);
          }}
        >
          {["all", ...statuses.slice(0, 4)].map((k) => (
            <option key={k} value={k}>
              {k === "all" ? "Все строки" : k}
            </option>
          ))}
        </select>
        <progress value={d.total - todo} max={d.total || 1} />
        {d.total - todo} из {d.total} вне очереди
        <span className="push" />
        <button disabled={busy || !result.undo} onClick={() => act("undo")}>
          <Undo2 />
          Отменить последнее решение
        </button>
      </div>
      {!x ? (
        <section>
          Очередь пуста. Выберите другой статус или запустите сопоставление.
        </section>
      ) : (
        <div className="review">
          <section className="queue">
            <h3>Очередь · {result.total}</h3>
            {result.total > 40 && (
              <div className="bar">
                <button
                  disabled={!result.start}
                  onClick={() => open(result.previousPage)}
                >
                  Назад
                </button>
                <small>
                  {result.start + 1}–{Math.min(result.total, result.start + 40)}
                </small>
                <button
                  disabled={result.start + 40 >= result.total}
                  onClick={() => open(result.nextPage)}
                >
                  Далее
                </button>
              </div>
            )}
            {queue.map((a) => (
              <button
                key={a.key}
                className={a.key === x.key ? "chosen" : ""}
                onClick={() => open(a.key)}
              >
                <small>
                  {a.vendor} · {a.sku}
                </small>
                {a.title}
                <small>{a.reason}</small>
              </button>
            ))}
          </section>
          <div>
            <section className="pair">
              <div className="tags">
                {[x, y].map((a, j) => (
                  <div key={j}>
                    <small>
                      <Tag />{" "}
                      {j
                        ? "Кандидат · " + (a?.id || "—")
                        : x.vendor + " · " + (x.sku || "без SKU")}
                    </small>
                    <h2>{a?.title || "Выберите товар"}</h2>
                    <small>
                      {j
                        ? c
                          ? "Балл " +
                            score(c.score) +
                            " / 100 · TF-IDF " +
                            score(c.f[0])
                          : "Ручной выбор"
                        : money(a!.price, a!.currency) +
                          " · " +
                          a!.availability}
                    </small>
                  </div>
                ))}
              </div>
              <div className="reason">
                <TriangleAlert />
                {x.reason}{" "}
                {x.summary &&
                  !x.summary.exact &&
                  c &&
                  " · Отрыв " + score(x.summary.gap)}{" "}
                {c?.conflict.length > 0 && " · " + c!.conflict.join(", ")}
              </div>
              {Object.keys(x.attrs)
                .filter((k) => x.attrs[k] || y?.attrs[k])
                .map((k) => {
                  const a = x.attrs[k],
                    b = y?.attrs[k];
                  return (
                    <div
                      className={
                        "attr " +
                        (!a || !b ? "missing" : a === b ? "equal" : "diff")
                      }
                      key={k}
                    >
                      <span>{k}</span>
                      <b title={x.fragments?.[k]}>{a || "Нет данных"}</b>
                      <b title={y?.fragments?.[k]}>{b || "Нет данных"}</b>
                    </div>
                  );
                })}
              <div className="bar actions">
                {[
                  ["yes", "Подтвердить ↵"],
                  ["no", "Отклонить пару · R"],
                  ["none", "Без пары"],
                  ["create", "Создать товар"],
                  ["skip", "Пропустить · S"],
                ].map(([k, l]) => (
                  <button
                    key={k}
                    disabled={busy || (!y && ["yes", "no"].includes(k))}
                    className={k === "yes" ? "primary" : ""}
                    onClick={() => act(k)}
                  >
                    {k === "yes" ? (
                      <Check />
                    ) : k === "skip" ? (
                      <SkipForward />
                    ) : null}
                    {l}
                  </button>
                ))}
              </div>
            </section>
            <section>
              <div className="bar">
                <h2>Выбрать другой</h2>
                <span className="push" />
                <Search />
                <input
                  placeholder="Поиск по каталогу"
                  value={q}
                  onChange={(e) => {
                    search(e.target.value);
                    jump(0);
                  }}
                />
              </div>
              {q && (
                <div className="bar">
                  {lookup.error
                    ? String(lookup.error)
                    : lookup.isLoading
                      ? "Поиск…"
                      : "Найдено " + (lookup.data?.total || 0)}
                  <button
                    disabled={!searchPage}
                    onClick={() => jump(searchPage - 1)}
                  >
                    Назад
                  </button>
                  <button
                    disabled={
                      (searchPage + 1) * 60 >= (lookup.data?.total || 0)
                    }
                    onClick={() => jump(searchPage + 1)}
                  >
                    Далее
                  </button>
                </div>
              )}
              {(q
                ? ((lookup.data?.rows || []) as Row[])
                : candidates.map((a) => find(a.id)!).filter(Boolean)
              ).map((a) => (
                <button
                  className={"alternative " + (a === y ? "chosen" : "")}
                  key={a.id}
                  onClick={() => {
                    pick(a.id);
                    window.history.replaceState(
                      null,
                      "",
                      "#review/" +
                        encodeURIComponent(x.key) +
                        "/" +
                        encodeURIComponent(mode) +
                        "?candidate=" +
                        encodeURIComponent(a.id),
                    );
                  }}
                >
                  {a.title}
                  <span className="push" />
                  {score(candidates.find((v) => v.id === a.id)?.score)}
                  <ChevronRight />
                </button>
              ))}
            </section>
            <section>
              <h2>Решения по строке</h2>
              {result.log.map((l: Row, j: number) => (
                <p key={j}>
                  {new Date(l.time).toLocaleString(locale)} · {l.title} · {l.id}{" "}
                  · {l.cancelled ? "Отменено" : l.status} {l.note}
                </p>
              ))}
            </section>
          </div>
        </div>
      )}
    </>
  );
}

function Workspace(ctx: Context) {
  const { i, d, id, filter, offers, todo, api, send, space, change } = ctx;
  const initial = new URLSearchParams(location.hash.split("?")[1]);
  const [q, search] = use(initial.get("q") || ""),
    [status, statusSet] = use(initial.get("status") ?? filter),
    [vendor, vset] = use(initial.get("vendor") ?? (i === 3 ? id : "")),
    [sort, order] = use(initial.get("sort") || ""),
    [tab, show] = use(Number(initial.get("tab")) || 0),
    [chosen, select] = use<string[]>([]),
    [low, min] = use(Number(initial.get("low")) || 0),
    [high, max] = use(Number(initial.get("high") ?? 100)),
    [conflict, only] = use(initial.get("conflict") === "true"),
    [revision, setRev] = use(""),
    [run, past] = use(initial.get("run") || ""),
    [page, turn] = use(Number(initial.get("page")) || 0),
    [category, setCategory] = use(initial.get("category") || ""),
    [availability, available] = use(initial.get("availability") || ""),
    [noid, setNoid] = use(initial.get("noid") === "true"),
    [hidden, hide] = use<string[]>(
      (initial.get("hidden") || "").split(",").filter(Boolean),
    );
  const params = new URLSearchParams({
    q,
    status,
    vendor,
    sort,
    run,
    category,
    availability,
    scope: i === 3 ? "offers" : "catalog",
    noid: String(noid),
    conflict: String(conflict),
    low: String(low),
    high: String(high),
  });
  const table =
    i === 3 ? (status === "Ошибка" ? "Ошибки" : "Предложения") : "Каталог";
  const path = api + "rows?" + params + "&page=" + page + "&table=" + table;
  const listing = useQuery<Row>({
    queryKey: ["list", path, d.version],
    enabled: [2, 3, 6].includes(i),
    queryFn: () => fetchJSON(path),
  });
  const data: Row[] = listing.data?.rows || [],
    total = listing.data?.total || 0;
  const restore = space + i + params.toString() + page;
  useEffect(() => {
    if (![2, 3, 6].includes(i)) return;
    const url = new URLSearchParams(params);
    url.set("page", String(page));
    url.set("tab", String(tab));
    url.set("hidden", hidden.join(","));
    window.history.replaceState(
      null,
      "",
      "#" + paths[i] + "/" + encodeURIComponent(id) + "/?" + url,
    );
    const area = document.querySelector<HTMLElement>(".records .scroll");
    if (!area) return;
    area.scrollTop = Number(sessionStorage.getItem(restore) || 0);
    const save = () => sessionStorage.setItem(restore, String(area.scrollTop));
    area.addEventListener("scroll", save);
    return () => area.removeEventListener("scroll", save);
  }, [restore, tab, hidden, listing.data, id]);
  const pager = (
    <div className="bar">
      <button disabled={!page} onClick={() => turn(page - 1)}>
        Назад
      </button>
      {total} строк · стр. {page + 1}
      <button
        disabled={total <= 60 * (page + 1)}
        onClick={() => turn(page + 1)}
      >
        Далее
      </button>
    </div>
  );
  const visible = (col: string) => !hidden.includes(col);
  const fields =
    i === 3
      ? ["Первично", "Цена", "Поставщик", "Источник"]
      : ["Код", "MPN", "Бренд", "Категория"];
  const products: Row[] = d.products,
    vendors = Object.keys(d.vendors),
    currency = d.settings.currency,
    price = (n: number) => money(n, currency),
    product = (key: string) => products.find((a) => a.id === key),
    batches: Row[] = Object.values<Row>(d.batches).reverse();
  const history = (v = "") => (
    <Table
      heads={[
        "Источник",
        "Дата загрузки",
        "Строк",
        "Ошибок",
        "Режим",
        "Изменения",
      ]}
      rows={batches
        .filter((a) => !v || a.vendor === v)
        .map((a) => [
          a.vendor || "Каталог",
          new Date(a.time).toLocaleString(locale),
          a.count,
          a.errors,
          a.full ? "Полный" : "Частичный",
          a.stats && a.vendor ? (
            <details>
              <summary>
                Цены {a.stats.prices} · Решения {a.stats.reused}
              </summary>
              Новых {a.stats.new} · Пропало {a.stats.gone} · Изменилось SKU{" "}
              {a.stats.changed}
            </details>
          ) : (
            "—"
          ),
        ])}
    />
  );
  const supplier = (k: string) => d.vendors[k]?.name || k;
  const [dialog, form] = use<Row>();
  function edit(y?: Row) {
    form({ kind: "product", item: y || {}, create: !y });
  }
  function supplierEdit(k = "") {
    form({
      kind: "vendor",
      create: !k,
      item: {
        currency: d.settings.currency,
        unit: d.settings.unit,
        header: 1,
        ...d.vendors[k],
        id: k,
        name: supplier(k),
      },
    });
  }
  const editor = dialog && (
    <dialog
      className="edit"
      ref={(el) => {
        if (el && !el.open) el.showModal();
      }}
      onCancel={() => form(undefined)}
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const a: Row = Object.fromEntries(new FormData(e.currentTarget));
          for (const k in a) if (!String(a[k]).trim()) delete a[k];
          if (dialog.kind === "vendor") {
            a.id = dialog.item.id || a.name;
            a.header = Number(a.header);
          } else {
            a.create = dialog.create;
            a.revision = d.revision;
          }
          if (await send(dialog.kind, a)) form(undefined);
          else
            form({
              ...dialog,
              problem:
                "Не удалось сохранить. Проверьте код и обязательные поля.",
            });
        }}
      >
        <div className="bar">
          <h2>{dialog.kind === "product" ? "Карточка товара" : "Поставщик"}</h2>
          <span className="push" />
          <button
            aria-label="Закрыть"
            type="button"
            onClick={() => form(undefined)}
          >
            <X />
          </button>
        </div>
        {(dialog.kind === "product"
          ? [
              "id",
              "title",
              "brand",
              "mpn",
              "gtin",
              "category",
              "spec",
              "pack",
              "unit",
            ]
          : ["name", "note", "currency", "unit", "header"]
        ).map((k) => (
          <label key={k}>
            {d.labels[k] ||
              ({ name: "Название", header: "Строка заголовков" } as Row)[k]}
            <input
              name={k}
              required={["id", "name", "title", "header"].includes(k)}
              readOnly={k === "id" && !dialog.create}
              defaultValue={dialog.item[k]}
              type={["pack", "header"].includes(k) ? "number" : "text"}
              min="1"
            />
          </label>
        ))}
        {dialog.problem && <p className="warn">{dialog.problem}</p>}
        <button className="primary" disabled={ctx.busy}>
          Сохранить
        </button>
      </form>
    </dialog>
  );
  if (i === 1)
    return (
      <>
        <Importer key={id} vendor={id} d={d} api={api} send={send} />
        <section>
          <h2>История импорта</h2>
          {history()}
        </section>
      </>
    );
  if (i === 4) return <Review {...ctx} />;
  if (i >= 7) return <Lab {...ctx} />;
  if (i === 0) {
    if (!d.productCount && !d.total)
      return (
        <section className="welcome">
          <GitCompareArrows />
          <h2>Сравните прайсы поставщиков</h2>
          <p>
            Загрузите справочник товаров или откройте синтетический пример с
            тремя поставщиками.
          </p>
          <div className="bar">
            <button
              className="primary"
              onClick={async () => {
                if (
                  space === "demo" ||
                  !(await fetchJSON("/api/v1/demo/state?view=overview"))
                    .productCount
                )
                  await send("demo", {}, "demo");
                change("demo");
              }}
            >
              Открыть демо <ArrowRight />
            </button>
            <button onClick={() => go(1)}>Загрузить каталог</button>
          </div>
        </section>
      );
    return (
      <>
        <section>
          <div className="bar">
            <h2>Текущие предложения · {d.total}</h2>
            <span className="push" />
            <button
              className="primary"
              onClick={() => go(d.runs.length ? 4 : 3)}
            >
              {d.runs.length ? "Продолжить проверку" : "Сопоставить"}{" "}
              <ArrowRight />
            </button>
          </div>
          <p>
            {d.runs.length
              ? "Последний запуск · " +
                new Date(d.runs.at(-1).time).toLocaleString(locale) +
                " · " +
                d.runs.at(-1).model +
                " · автоматически " +
                d.runs.at(-1).auto +
                " из " +
                d.runs.at(-1).total
              : "Запусков пока нет"}
          </p>
          <div className="stats">
            {statuses.map((k) => (
              <button key={k} onClick={() => go(3, "", k)}>
                {badge(k)}
                <strong>{d.counts[k] || 0}</strong>
              </button>
            ))}
          </div>
        </section>
        <section>
          <h2>Изменения цен</h2>
          <Table
            heads={["Предложение", "Поставщик", "Цена", "Изменение"]}
            rows={d.changes.map((a: Row) => [
              <a href={"#review/" + a.key}>{a.title}</a>,
              supplier(a.vendor),
              money(a.price, a.currency),
              money(a.delta, a.currency),
            ])}
          />
        </section>
        <section>
          <h2>Недавние загрузки</h2>
          {history()}
        </section>
      </>
    );
  }
  if (i === 5 || (i === 2 && tab === 1))
    return (
      <>
        <div className="bar">
          {i === 2 && <button onClick={() => show(0)}>Товары</button>}
          {editor}
          <button onClick={() => supplierEdit()}>
            <Plus />
            Добавить поставщика
          </button>
        </div>
        {vendors.map((k) => (
          <section key={k}>
            <div className="bar">
              <h2>{supplier(k)}</h2>
              {d.vendorStats[k] || 0} предложений
              <span className="push" />
              <button onClick={() => supplierEdit(k)}>Изменить</button>
              <button onClick={() => go(3, k)}>Предложения</button>
              <button onClick={() => go(1, k)}>Загрузить прайс</button>
            </div>
            <p>
              {d.latest[k] ? "Прайс от " + date(d.latest[k]) : "Нет прайсов"} ·{" "}
              {d.vendors[k].note} ·{" "}
              {d.vendors[k].currency || d.settings.currency} /{" "}
              {d.vendors[k].unit || d.settings.unit} · Устарело{" "}
              {d.stale[k] || 0} · Шаблон{" "}
              {d.templates[k]?.mapping
                .map((m: string) => d.labels[m] || "—")
                .join(" / ") || "ещё не задан"}
            </p>
            {history(k)}
          </section>
        ))}
        {!vendors.length && <p>Поставщиков пока нет</p>}
      </>
    );
  const bar = (
    <div className="bar">
      <Search />
      <input
        placeholder="Название, код или MPN"
        value={q}
        onChange={(e) => {
          search(e.target.value);
          turn(0);
        }}
      />
      <select value={sort} onChange={(e) => order(e.target.value)}>
        <option value="">По порядку</option>
        <option value="title">По названию</option>
        <option value={i === 3 ? "price" : "best"}>Сначала дешевле</option>
      </select>
      <details className="columns">
        <summary>Столбцы</summary>
        <div>
          {fields.map((k) => (
            <label key={k}>
              <input
                type="checkbox"
                checked={visible(k)}
                onChange={() =>
                  hide(
                    visible(k) ? [...hidden, k] : hidden.filter((a) => a !== k),
                  )
                }
              />
              {k}
            </label>
          ))}
        </div>
      </details>
      {i !== 3 && (
        <>
          <select
            aria-label="Наличие"
            value={availability}
            onChange={(e) => {
              available(e.target.value);
              turn(0);
            }}
          >
            <option value="">Любое наличие</option>
            <option value="yes">Есть цена</option>
            <option value="no">Без доступной цены</option>
          </select>
          {!!d.categories.length && (
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                turn(0);
              }}
            >
              <option value="">Все категории</option>
              {d.categories.map((k: string) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          )}
        </>
      )}
      {listing.isLoading && "Загружаем…"}
      {listing.error && (
        <button onClick={() => listing.refetch()}>
          {String(listing.error)} · Повторить
        </button>
      )}
      <a
        href={
          api +
          "export?" +
          params +
          "&table=" +
          (i === 3
            ? status === "Ошибка"
              ? "Ошибки"
              : "Предложения"
            : "Каталог")
        }
      >
        CSV
      </a>
      <a href={api + "export?" + params}>Excel по фильтру</a>
    </div>
  );
  if (i === 3) {
    const list = data;
    return (
      <>
        <section>
          <div className="bar">
            <select
              aria-label="Версия каталога"
              value={revision || d.revision}
              onChange={(e) => setRev(e.target.value)}
            >
              {d.revisions.map((v: string) => (
                <option value={v} key={v}>
                  Каталог v{v} {+v !== d.revision ? "· только сравнение" : ""}
                </option>
              ))}
            </select>
            {vendors.map((k) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={chosen.includes(k)}
                  onChange={() =>
                    select(
                      chosen.includes(k)
                        ? chosen.filter((v) => v !== k)
                        : [...chosen, k],
                    )
                  }
                />
                {supplier(k)}
              </label>
            ))}
            <span className="push" />
            <button
              className="primary"
              disabled={
                !d.productCount ||
                !d.total ||
                ctx.busy ||
                d.jobs.some(
                  (j: Row) =>
                    j.kind === "match" &&
                    ["В очереди", "В работе"].includes(j.status),
                )
              }
              onClick={() =>
                send("match", {
                  vendors: chosen,
                  revision: +revision || d.revision,
                })
              }
            >
              Запустить · {chosen.length || vendors.length} прайса
            </button>
          </div>
        </section>
        <section className="records">
          {bar}
          {run && (
            <p>
              Снимок исходных решений выбранного запуска. Для редактирования
              вернитесь к текущим строкам.
            </p>
          )}
          <div className="bar">
            <select
              value={vendor}
              onChange={(e) => {
                vset(e.target.value);
                turn(0);
              }}
            >
              <option value="">Все поставщики</option>
              {vendors.map((k) => (
                <option key={k} value={k}>
                  {supplier(k)}
                </option>
              ))}
            </select>
            <select
              value={status}
              onChange={(e) => {
                statusSet(e.target.value);
                turn(0);
              }}
            >
              <option value="">Все статусы</option>
              {statuses.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            <select
              value={run}
              onChange={(e) => {
                past(e.target.value);
                turn(0);
              }}
            >
              <option value="">Все запуски</option>
              {d.runs.map((r: Row) => (
                <option key={r.id} value={r.id}>
                  {r.id} · v{r.revision} · {r.model} · авто {r.auto}/{r.total}
                </option>
              ))}
            </select>
            <label>
              <input
                type="checkbox"
                checked={conflict}
                onChange={(e) => {
                  only(e.target.checked);
                  turn(0);
                }}
              />{" "}
              Конфликты
            </label>
            <label>
              <input
                type="checkbox"
                checked={noid}
                onChange={(e) => {
                  setNoid(e.target.checked);
                  turn(0);
                }}
              />{" "}
              Без точного ID
            </label>{" "}
            Баллы{" "}
            <input
              type="number"
              value={low}
              onChange={(e) => {
                min(+e.target.value);
                turn(0);
              }}
            />{" "}
            —{" "}
            <input
              type="number"
              value={high}
              onChange={(e) => {
                max(+e.target.value);
                turn(0);
              }}
            />
          </div>
          <Table
            heads={[
              "Исходное название",
              "Кандидат",
              "Основание",
              "Балл",
              "Статус",
              ...fields.filter(visible),
            ]}
            rows={list.map((a) => [
              <>
                {a.title || a.raw?.join(" ") || "Без названия"}
                <small>
                  {a.vendor} · {a.sku}
                </small>
              </>,
              a.candidate || product(a.link || a.candidates?.[0]?.id)?.title,
              a.reason,
              score(a.score),
              <>
                {badge(a.status)}
                {run && <small>Сейчас · {a.current}</small>}
              </>,
              ...[
                a.initial,
                money(a.price, a.currency),
                supplier(a.vendor),
                a.source,
              ].filter((_, j) => visible(fields[j])),
            ])}
            on={
              status === "Ошибка" || run
                ? undefined
                : (j) => go(4, list[j].key, status)
            }
          />
          {pager}
        </section>
      </>
    );
  }
  const y = product(id),
    linked = offers.filter((x) => x.link === id);
  return (
    <>
      {editor}
      {i === 2 && (
        <div className="bar">
          {["Товары", "Поставщики", "Дубликаты"].map((k, j) => (
            <button
              className={j === tab ? "chosen" : ""}
              key={k}
              onClick={() => show(j)}
            >
              {k}
            </button>
          ))}
          <span className="push" />
          <button onClick={() => edit()}>Добавить карточку</button>
        </div>
      )}
      {tab === 2 ? (
        <section>
          <Table
            heads={["Товар", "Возможный дубль", "Сходство", "Решение"]}
            rows={Object.values<Row>(d.duplicates).map((r) => [
              r.left,
              r.right,
              score(r.score),
              r.decision ||
                ["Дубль", "Разные"].map((k) => (
                  <button
                    key={k}
                    onClick={() =>
                      send("duplicate", {
                        key: r.key,
                        decision: k,
                        action: "duplicate",
                      })
                    }
                  >
                    {k}
                  </button>
                )),
            ])}
          />
        </section>
      ) : (
        <section className="records">
          {bar}
          <p>
            Минимум при подтверждённом наличии · {currency} / {d.settings.unit}{" "}
            · до {d.settings.days} дней
          </p>
          <Table
            heads={[
              "Товар",
              ...fields.filter(visible),
              "Лучшая цена",
              "Лидеры",
              ...(i === 6 ? vendors.map(supplier) : []),
            ]}
            rows={data.map((a) => [
              a.title,
              ...[a.id, a.mpn, a.brand, a.category].filter((_, j) =>
                visible(fields[j]),
              ),
              <b>{price(a.best)}</b>,
              a.leaders.map(supplier).join(", ") || "—",
              ...(i === 6
                ? vendors.map((k) =>
                    a.prices[k]
                      ? price(a.prices[k])
                      : a.conditions[k]?.join(", ") || "Нет предложения",
                  )
                : []),
            ])}
            selected={data.findIndex((a) => a.id === id)}
            on={(j) => go(i, data[j].id)}
          />
          {pager}
        </section>
      )}
      {i === 6 && (
        <section>
          <h2>Изменения ассортимента</h2>
          <Table
            heads={["Товар", "Поставщик", "Состояние"]}
            rows={d.assortment.map((a: Row) => [
              a.title,
              a.vendor,
              a.active ? "Новый" : "Исчез",
            ])}
          />
        </section>
      )}
      {y && (
        <section className="drawer" aria-label="Сведения о товаре">
          <div className="bar">
            <h2>{y.title}</h2>
            <span className="push" />
            <button onClick={() => edit(y)}>Изменить</button>
            <button onClick={() => go(i)}>
              <X />
            </button>
          </div>
          <p>
            {y.id} · {y.mpn} · {y.spec}{" "}
            {Object.values(y.attrs).filter(Boolean).join(" · ")}
          </p>
          {!linked.length && <p>Нет предложений</p>}
          {linked.map((a) => (
            <section key={a.key}>
              <a href={"#review/" + a.key}>
                {supplier(a.vendor)} · {a.sku} · {a.title}
              </a>
              <p>
                {a.availability} · {a.qty ?? "?"} · {a.unit} × {a.pack} ·{" "}
                {a.reason}
              </p>
              {a.delta != null && (
                <p>
                  Изменение {a.delta > 0 ? "+" : ""}
                  {money(a.delta, a.currency)}
                </p>
              )}
              {a.excluded > 0 && (
                <p>Исключено несопоставимых снимков · {a.excluded}</p>
              )}
              <a href={"#review/" + a.key}>
                <Chart
                  pts={a.history.map((v: Row, j: number) => [
                    j / (a.history.length - 1 || 1),
                    v.price / Math.max(...a.history.map((v: Row) => v.price)),
                  ])}
                />
              </a>
              <Table
                heads={["Дата", "Цена", "Остаток"]}
                rows={a.history.map((v: Row) => [
                  date(v.date),
                  money(v.price, v.currency),
                  v.qty,
                ])}
              />
            </section>
          ))}
          <h3>Журнал решений</h3>
          {d.log
            .filter((l: Row) => l.id === id || l.link === id)
            .map((l: Row, j: number) => (
              <p key={j}>
                {new Date(l.time).toLocaleString(locale)} · {l.title} ·{" "}
                {l.status} {l.note}
              </p>
            ))}
        </section>
      )}
    </>
  );
}
function Chart({ pts }: { pts: number[][] }) {
  return (
    <svg className="chart" viewBox="0 0 310 105">
      <polyline
        points={pts
          .map(([x, y]) => [5 + 300 * x, 100 - y * 95].join(","))
          .join(" ")}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
      />
      {pts.map(([x, y], j) => (
        <circle
          key={j}
          cx={5 + 300 * x}
          cy={100 - y * 95}
          r="2"
          fill="currentColor"
        />
      ))}
    </svg>
  );
}
function Lab({ d, api, send, i, space, toggle }: Context) {
  const [cfg, set] = use<Row>(d.settings);
  const { data: r, error } = useQuery<Row>({
    queryKey: [api, cfg, d.version],
    queryFn: () =>
      fetchJSON(
        api + "lab?" + new URLSearchParams(cfg as Record<string, string>),
      ),
  });
  function field(k: string, v: any) {
    set({ ...cfg, [k]: v });
  }
  const results = (a: Row) => (
    <div className="metrics">
      <div>
        Точность<b>{percent(a.precision)}</b>
        {a.correct} / {a.auto}
      </div>
      <div>
        Охват<b>{percent(a.coverage)}</b>
        {a.auto} / {a.total}
      </div>
      <div>
        Проверка<b>{a.review}</b>Правила · {a.rules}
      </div>
    </div>
  );
  return (
    <>
      <section>
        <div className="bar">
          <h2>{i === 7 ? "Симулятор порога" : "Параметры набора"}</h2>
          <select
            value={cfg.model}
            onChange={(e) => field("model", e.target.value)}
          >
            {d.models.map((k: string) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <span>Активна · {d.settings.model}</span>
          <span className="push" />
          <button
            onClick={() =>
              confirm("Применить к будущим запускам?") && send("settings", cfg)
            }
          >
            Применить
          </button>
        </div>
        {i === 8 && (
          <div className="bar">
            <button onClick={() => toggle()}>Сменить тему</button>
            <label>
              Формат чисел и дат{" "}
              <select
                value={cfg.locale}
                onChange={(e) => field("locale", e.target.value)}
              >
                {["ru-RU", "ru-BY", "ru-KZ"].map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
            {["currency", "unit", "days"].map((k, j) => (
              <label key={k}>
                {["Валюта", "Единица", "Актуальность, дней"][j]}{" "}
                <input
                  size={6}
                  value={cfg[k]}
                  onChange={(e) =>
                    field(k, j === 2 ? +e.target.value : e.target.value)
                  }
                />
              </label>
            ))}
            <label>
              Строка заголовков{" "}
              <input
                type="number"
                min="1"
                value={cfg.header ?? 1}
                onChange={(e) => field("header", +e.target.value)}
              />
            </label>
            <label>
              Импорт по умолчанию{" "}
              <select
                value={String(cfg.full ?? true)}
                onChange={(e) => field("full", e.target.value === "true")}
              >
                <option value="true">Полный снимок</option>
                <option value="false">Частичное обновление</option>
              </select>
            </label>
            {space === "demo" && (
              <button
                onClick={() =>
                  confirm("Пересоздать демо с потерей решений демо?") &&
                  send("demo", { confirmed: true })
                }
              >
                Сбросить демо
              </button>
            )}
          </div>
        )}
        <div className="bar">
          {["threshold", "gap"].map((k, j) => (
            <label key={k}>
              {j ? "Отрыв" : "Порог"} {Math.round(cfg[k] * 100)}{" "}
              <input
                type="range"
                min={0}
                max={100}
                value={Math.round(cfg[k] * 100)}
                onChange={(e) => field(k, +e.target.value / 100)}
              />
            </label>
          ))}
        </div>
        {error ? (
          String(error)
        ) : !r ? (
          "Пересчёт…"
        ) : (
          <>
            <p>Валидация · {r.source} · баллы 0–100, без калибровки</p>
            {results(r.sim)}
            <p>
              Прогноз по оценённым строкам выбранной модели без закреплённых
              решений · автоматических {r.forecast.auto} из {r.forecast.total},
              к проверке {r.forecast.review}. Эталон отсутствует.
            </p>
          </>
        )}
      </section>
      {r && i === 7 && (
        <>
          <section>
            <div className="bar">
              <h2>Эксперимент · {r.version}</h2>
              <span className="push" />
              <a href={api + "export?table=Метки"}>Скачать метки</a>
              <button
                disabled={d.jobs.some(
                  (j: Row) =>
                    j.kind === "train" &&
                    ["В очереди", "В работе"].includes(j.status),
                )}
                onClick={() => send("train")}
              >
                Обучить версию
              </button>
            </div>
            <h3>Сравнение версий на независимом контроле</h3>
            <p>
              35 семейств · {r.comparison?.[0]?.total || 0} строк · одинаковый
              порог и отрыв. Данные не участвуют в выборе порога.
            </p>
            <Table
              heads={[
                "Версия",
                "Обучение",
                "Метки",
                "Точность",
                "Охват",
                "Проверка",
              ]}
              rows={r.comparison.map((m: Row) => [
                m.version,
                date(m.time),
                m.feedback,
                percent(m.precision),
                percent(m.coverage),
                m.review,
              ])}
            />
            <p>
              {date(r.time)} · {r.pairs} пар · ручных меток {r.feedback} · seed{" "}
              {r.seed}
            </p>
            <details>
              <summary>Данные и параметры эксперимента</summary>
              <p>
                {r.source} · семейства обучения{" "}
                {r.splits[0][1] + (r.variantSplit?.[1] ?? 0)}, валидации{" "}
                {r.splits[1][1]}, теста {r.splits[2][1]}. Обучение и оценка{" "}
                {r.seconds.toFixed(1)} с.
              </p>
              <p style={{ overflowWrap: "anywhere" }}>SHA-256 · {r.hash}</p>
              <p>
                {Object.entries(r.versions)
                  .map(([k, v]) => k + " " + v)
                  .join(" · ")}
              </p>
            </details>
            <h3>Тест · синтетические семейства</h3>
            {results(r.test)}
            <p>
              По правилам {r.test.rules}, по модели {r.test.auto - r.test.rules}
              . Доля ручной проверки {percent(r.test.review / r.test.total)}.
            </p>
            <h3>Без идентификаторов</h3>
            {results(r.noID)}
            <p>
              Ложных связей для отсутствующих товаров · {r.test.falseLinks}.
              Потерянных верных связей · {r.test.lost}. На реальных прайсах
              качество может отличаться.
            </p>
            <p>
              Поиск{" "}
              {Object.keys(r.recall)
                .map((k) => "Recall@" + k + " " + percent(r.recall[k]))
                .join(" · ")}
            </p>
            <Table
              heads={[
                "Метод",
                "Precision",
                "Recall",
                "F1",
                "TN / FP · FN / TP",
                "PR · X полнота, Y точность",
              ]}
              rows={Object.keys(r.methods).map((k) => {
                const a = r.methods[k];
                return [
                  k,
                  percent(a.precision),
                  percent(a.recall),
                  percent(a.f1),
                  a.matrix.map((m: number[]) => m.join(" / ")).join(" · "),
                  <Chart pts={a.curve.map(([p, r]: number[]) => [r, p])} />,
                ];
              })}
            />
          </section>
          <section>
            <h2>Важность признаков</h2>
            {Object.keys(r.importance).map((k) => (
              <div className="importance" key={k}>
                {k}
                <progress max={100} value={r.importance[k]} />
                {r.importance[k].toFixed(2)}
              </div>
            ))}
          </section>
          <section>
            <h2>Пропущенные или неверные связи</h2>
            <Table
              heads={["Название", "Эталон", "Кандидат", "Балл", "Пропуски"]}
              rows={r.errors.map((a: Row) => [
                a.title,
                a.truth,
                a.id,
                score(a.score),
                a.missing.join(", "),
              ])}
            />
          </section>
        </>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={qc}>
    <App />
  </QueryClientProvider>,
);
