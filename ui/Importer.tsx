import { useState as use } from "react";
import { FileUp } from "lucide-react";
import { type Row, fetchJSON } from "./shared";
export function Importer({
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
