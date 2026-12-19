"""Headless Chrome against a disposable SQLite installation."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

tmp = tempfile.TemporaryDirectory()
os.environ["STATE"] = tmp.name
os.environ.pop("DATABASE_URL", None)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = str(sock.getsockname()[1])
url = "http://127.0.0.1:" + port


def launch(*args):
    return subprocess.Popen([sys.executable, *args], stdout=subprocess.DEVNULL)


def stop(process):
    import psutil

    children = psutil.Process(process.pid).children(recursive=True)
    for child in children:
        child.terminate()
    psutil.wait_procs(children, timeout=5)
    process.terminate()
    process.wait()


def server():
    api = launch("-m", "uvicorn", "api:app", "--port", port)
    for _ in range(100):
        try:
            if httpx.get(url + "/api/v1/ready").is_success:
                return api
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    api.terminate()
    raise RuntimeError("API")


def state():
    return httpx.get(url + "/api/v1/mine/state").json()


def row(k):
    return next(x for x in state()["offers"] if x["sku"] == k)


def run(page):
    global api
    errors = []
    page.set_default_timeout(45000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    page.on("dialog", lambda a: a.accept("Проверено"))
    page.goto(url)

    def click(s):
        page.get_by_text(s, exact=True).first.click()

    def upload(name, vendor="", days=2, before="", after=""):
        click("Импорт")
        page.get_by_label("Роль").select_option("price" if vendor else "catalog")
        if vendor:
            page.get_by_placeholder("Поставщик").fill(vendor)
            page.locator("[type=date]").fill(str(date.today() - timedelta(days=days)))
        data = Path("examples/acceptance/" + name).read_bytes()
        if before:
            data = data.replace(before.encode(), after.encode())
        page.locator("[type=file]").set_input_files(
            dict(name=name, mimeType="text/csv", buffer=data)
        )
        page.get_by_text("Импортировать ·").click()
        page.locator(".notice").first.filter(has_text="Готово").wait_for()
        page.get_by_text("Импортировать ·").wait_for(state="hidden")
        page.locator(".notice").first.filter(has_text="Готово").wait_for()
        print("import", name, flush=True)
        click("Обзор")

    click("Загрузить каталог")
    upload("catalog.csv")
    upload("sever.csv", "Север")
    upload("vektor.csv", "Вектор")
    click("Сопоставление")
    page.get_by_text("Запустить ·").click()
    page.locator("td").filter(has_text="Уникальный").first.wait_for()
    page.locator('nav a[href="#review"]').click()
    page.locator(".queue button").filter(has_text="0002").click()
    page.locator(".alternative").filter(has_text="256 GB White").click()
    click("Подтвердить ↵")
    page.wait_for_function(
        "document.body.innerText.includes('Подтвердить') && document.querySelector('.tags').innerText.includes('0003')"
    )
    assert row("0002")["link"] == "P-03"
    click("Отменить последнее решение")
    page.locator(".tags").get_by_text("0002", exact=False).wait_for()
    page.locator(".alternative").filter(has_text="256 GB White").click()
    click("Подтвердить ↵")
    page.locator(".tags").get_by_text("0003", exact=False).wait_for()
    page.reload()
    click("Сопоставление")
    page.locator("tr").filter(has_text="0002").filter(has_text="256 GB White").wait_for()
    stop(api)
    api = server()
    assert row("0002")["link"] == "P-03"
    page.reload()
    page.locator("tr").filter(has_text="0004").click()
    click("Создать товар")
    page.get_by_text("Очередь пуста.", exact=False).wait_for()
    upload("vektor.csv", "Вектор")
    upload("vektor.csv", "Вектор", 1, "51200", "54000")
    assert row("B01")["delta"] == 280000 and len(row("B01")["history"]) == 2
    upload("sever.csv", "Север", 1, "53500", "54200")
    assert row("0002")["link"] == "P-03"
    upload("sever.csv", "Север", 0, "256 GB;", "128 GB Graphite;")
    assert row("0002")["blocked"]
    with page.expect_download() as dl:
        click("Excel")
    assert len(load_workbook(open(dl.value.path(), "rb")).sheetnames) == 6
    page.locator("header select").select_option("demo")
    click("Открыть демо")
    page.get_by_text("Продолжить проверку").wait_for(timeout=45000)
    page.locator('nav a[href="#review"]').click()
    page.locator(".tags").wait_for()
    first = page.locator(".tags").inner_text()
    page.locator(".queue").get_by_text("Далее").click()
    page.locator(".queue").get_by_text("41–80").wait_for()
    assert page.locator(".tags").inner_text() != first
    page.locator(".queue").get_by_text("Назад").click()
    page.locator(".queue").get_by_text("1–40").wait_for()
    assert page.locator(".tags").inner_text() == first
    for w, h in [(1366, 768), (1920, 1080), (390, 844)]:
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), w
        assert (
            page.locator(".actions").bounding_box()["y"]
            > page.locator(".reason").bounding_box()["y"]
            + page.locator(".reason").bounding_box()["height"]
        )
        if w > 1000:
            assert (
                page.locator(".actions").bounding_box()["y"]
                + page.locator(".actions").bounding_box()["height"]
                < h
            )
        page.screenshot(path=f"docs/review-{w}.png")
    page.set_viewport_size(dict(width=1366, height=768))
    click("Каталог")
    page.get_by_placeholder("Название, код или MPN").fill("Z3100")
    page.wait_for_function("document.querySelectorAll('tbody tr').length===5")
    page.locator("tbody tr").first.click()
    page.locator(".drawer").wait_for()
    page.reload()
    page.locator(".drawer").wait_for()
    assert page.get_by_placeholder("Название, код или MPN").input_value() == "Z3100"
    page.go_back()
    page.wait_for_function("document.querySelectorAll('tbody tr').length===5")
    assert page.get_by_placeholder("Название, код или MPN").input_value() == "Z3100"
    click("Добавить карточку")
    page.locator("dialog input[name=id]").fill("UI-12")
    page.locator("dialog input[name=title]").fill("Test SSD X12 128GB")
    click("Сохранить")
    page.locator("dialog").wait_for(state="hidden")
    page.get_by_placeholder("Название, код или MPN").fill("UI-12")
    page.get_by_text("Test SSD X12 128GB").wait_for()
    click("Аналитика")
    page.locator(".records tbody tr").first.wait_for()
    page.locator(".records tbody tr").first.click()
    page.locator(".drawer").wait_for()
    page.locator('nav a[href="#lab"]').click()
    page.get_by_text("Пересчёт…").wait_for(state="hidden")
    page.locator("[type=range]").first.press("Home")
    page.get_by_text("Порог 0").wait_for()
    page.get_by_label("Тема").click()
    page.reload()
    page.locator(".dark").wait_for()
    page.get_by_text("Важность признаков").wait_for()
    page.screenshot(path="docs/lab.png")
    page.get_by_text("Сравнение версий на независимом контроле").wait_for()
    click("Обучить версию")
    page.wait_for_function(
        "document.querySelectorAll('article section:first-of-type select option').length===2",
        timeout=90000,
    )
    selector = page.locator("article section").first.locator("select").first
    selector.select_option(index=1)
    version = selector.input_value()
    click("Применить")
    page.get_by_text("Активна · " + version, exact=False).first.wait_for()
    selector.select_option("base")
    click("Применить")
    page.get_by_text("Активна · base", exact=False).first.wait_for()
    page.reload()
    page.get_by_text("Важность признаков").wait_for()
    assert selector.input_value() == "base"
    assert not errors, errors
    print("Browser checks complete", flush=True)


if __name__ == "__main__":
    subprocess.run([sys.executable, "bootstrap.py"], check=True)
    api = server()
    worker = launch("worker.py")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("BROWSER", "chrome"))
            page = browser.new_page(viewport=dict(width=1366, height=768))
            try:
                run(page)
            except Exception:
                print(page.locator("body").inner_text()[:1000])
                raise
            finally:
                page.close()
                browser.close()
    finally:
        stop(api)
        stop(worker)
        tmp.cleanup()
