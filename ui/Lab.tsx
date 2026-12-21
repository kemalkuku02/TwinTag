import { Chart } from "./Chart";
import { useState as use } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  type Row,
  type Context,
  score,
  percent,
  date,
  fetchJSON,
  Table,
} from "./shared";
export function Lab({ d, api, send, i, space, toggle }: Context) {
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
