import { type ReactNode } from "react";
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
} from "lucide-react";
export type Row = Record<string, any>;
export const pages = [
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
export let locale = "ru-RU";
export const money = (n: number, c = "RUB") =>
  n == null
    ? "—"
    : (n / 100).toLocaleString(locale) + " " + (c === "RUB" ? "₽" : c);
export const percent = (n: number) =>
  n == null ? "Нет данных" : (100 * n).toFixed(1) + "%";
export const score = (n: number) =>
  n == null ? "—" : Math.round(n * 1000) / 10;
export const date = (v: string) => new Date(v).toLocaleDateString(locale);
export const statuses = [
  "Автоматически",
  "Вручную",
  "Проверка",
  "Без пары",
  "Ошибка",
];
export function badge(v: string) {
  return <span className={"badge s" + statuses.indexOf(v)}>{v}</span>;
}
export function go(i: number, id = "", filter = "") {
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
export async function fetchJSON(path: string, data?: Row | FormData) {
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
export function Table({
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
export type Context = {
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

export function setLocale(value: string) {
  locale = value;
}
