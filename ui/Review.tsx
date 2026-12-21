import { useState as use, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Check,
  Undo2,
  ChevronRight,
  Tag,
  Search,
  SkipForward,
  TriangleAlert,
} from "lucide-react";
import {
  type Row,
  type Context,
  money,
  score,
  locale,
  statuses,
  go,
  fetchJSON,
} from "./shared";
export function Review({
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
                        (c?.conflict.includes(k)
                          ? "diff"
                          : !a || !b
                            ? "missing"
                            : a === b
                              ? "equal"
                              : "diff")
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
