import { useState as use, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { type Row, type Context, paths, fetchJSON } from "./shared";
export function useListing({ i, d, id, space, filter, api }: Context) {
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
  return {
    page,
    tab,
    show,
    chosen,
    select,
    vendor,
    vset,
    low,
    min,
    high,
    max,
    conflict,
    only,
    revision,
    setRev,
    run,
    past,
    status,
    statusSet,
    noid,
    setNoid,
    data,
    turn,
    total,
    fields,
    pager,
    bar,
    visible,
  };
}
