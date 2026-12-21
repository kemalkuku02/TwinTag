import { X } from "lucide-react";
import { useState as use } from "react";
import { type Row, type Context } from "./shared";
export function useEditor(ctx: Context) {
  const { d, send } = ctx;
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
  return { editor, edit, supplierEdit, supplier };
}
