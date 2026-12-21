import {
  type Row,
  type Context,
  money,
  score,
  statuses,
  badge,
  go,
  Table,
} from "./shared";
import { useListing } from "./useListing";
export function Matching({
  ctx,
  listing,
}: {
  ctx: Context;
  listing: ReturnType<typeof useListing>;
}) {
  const { d, send } = ctx;
  const {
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
    fields,
    pager,
    bar,
    visible,
  } = listing;
  const products: Row[] = d.products,
    product = (key: string) => products.find((a) => a.id === key),
    vendors = Object.keys(d.vendors),
    supplier = (k: string) => d.vendors[k]?.name || k;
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
