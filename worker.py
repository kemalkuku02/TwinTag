import json
import time
import traceback

from api import staged
from domain import publish, uid
from storage import claim, db, finish, read, root, save


def step():
    j = claim()
    if not j:
        return False

    def progress(msg):
        with db.begin() as c:
            finish(c, j, "В работе", msg)

    try:
        p = json.loads(j.payload)
        d, v = read(j.space)
        if j.kind == "preview":
            from sheets import digest, preview

            progress("Проверка строк")
            data = (root / (p["token"] + ".raw")).read_bytes()
            params = p["params"]
            rows = preview(data, p["ext"], params, d["templates"])
            params.update(
                mapping=rows["mapping"], checksum=digest(data.hex()), format=p["ext"]
            )
            (root / p["token"]).write_text(
                json.dumps([j.space, params, rows], ensure_ascii=False), encoding="utf8"
            )
            with db.begin() as c:
                finish(c, j, "Готово", str(len(rows["rows"])) + " строк")
            return True
        if j.kind == "import":
            params, data = staged(j.space, p["token"])
            progress("Публикация · " + str(len(data["rows"])))
            publish(d, params, data)
        elif j.kind == "match":
            from matching import match

            match(d, p, progress, j.space)
        elif j.kind == "demo":
            from demo import demo

            d = demo(progress)
        elif j.kind == "train":
            from experiment import train

            key = uid()
            train(key, d, progress)
            d["models"].append(key)
        save(j.space, d, v, j)
    except Exception as e:
        traceback.print_exc()
        try:
            with db.begin() as c:
                finish(c, j, "Ошибка", str(e) or type(e).__name__)
        except ValueError:
            # A different worker owns the lease and will publish its own result.
            pass
    return True


if __name__ == "__main__":
    while True:
        if not step():
            time.sleep(0.4)
