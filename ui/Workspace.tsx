import { X } from "lucide-react";
import { Chart } from "./Chart";
import { GitCompareArrows, ArrowRight, Plus } from "lucide-react";
import {
  type Row,
  type Context,
  money,
  score,
  locale,
  date,
  statuses,
  badge,
  go,
  fetchJSON,
  Table,
} from "./shared";
import { useListing } from "./useListing";
import { useEditor } from "./useEditor";
import { Matching } from "./Matching";
import { Importer } from "./Importer";
import { Review } from "./Review";
import { Lab } from "./Lab";
export function Workspace(ctx: Context) {
  const { i, d, id, offers, api, send, space, change } = ctx;
  const listing = useListing(ctx);
  const { data, tab, show, fields, visible, bar, pager } = listing;
  const { editor, edit, supplier, supplierEdit } = useEditor(ctx);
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
  if (i === 3) return <Matching ctx={ctx} listing={listing} />;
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
