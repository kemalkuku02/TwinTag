"""Record the acceptance scenario in disposable Chrome and SQLite."""

import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import browser_check as rig


def seed():
    from domain import publish
    from sheets import preview
    from storage import db, read, root, save

    if root.resolve() != Path(rig.tmp.name).resolve() or db.dialect.name != "sqlite":
        raise RuntimeError("Demo requires disposable SQLite")
    d, v = read("mine")
    for name, vendor in [("catalog", ""), ("sever", "Север"), ("vektor", "Вектор")]:
        source = Path("examples/acceptance") / (name + ".csv")
        params = dict(role="price" if vendor else "catalog", vendor=vendor)
        publish(d, params, preview(source.read_bytes(), "csv", params, d["templates"]))
    save("mine", d, v)
    db.dispose()


def record(page):
    page.set_default_timeout(12000)

    def visit(path):
        page.locator(f'nav a[href="#{path}"]').click()

    def pause(seconds=2):
        page.wait_for_timeout(1000 * seconds)

    page.goto(rig.url + "/#match")
    page.get_by_text("Запустить ·").wait_for()
    pause(1.5)
    page.get_by_text("Запустить ·").click()
    page.locator("td").filter(has_text="Уникальный").first.wait_for()
    pause(2.5)
    visit("review")
    page.locator(".queue button").filter(has_text="0002").click()
    pause()
    page.locator(".alternative").filter(has_text="256 GB White").click()
    pause()
    page.get_by_text("Подтвердить ↵", exact=True).click()
    page.locator(".tags").get_by_text("0003", exact=False).wait_for()
    pause(3)
    visit("prices")
    page.locator(".records tbody tr").first.wait_for()
    pause()
    page.locator(".records tbody tr").first.click()
    page.locator(".drawer").wait_for()
    pause(3)
    visit("lab")
    page.get_by_text("Важность признаков").wait_for()
    pause()
    page.get_by_label("Тема").click()
    pause(2)


if __name__ == "__main__":
    subprocess.run([sys.executable, "bootstrap.py"], check=True)
    seed()
    api = rig.server()
    worker = rig.launch("worker.py")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            size = dict(width=1440, height=900)
            ctx = browser.new_context(
                viewport=size, record_video_dir=rig.tmp.name, record_video_size=size
            )
            try:
                page = ctx.new_page()
                record(page)
                video = page.video
                ctx.close()
                video.save_as("docs/demo.webm")
            finally:
                browser.close()
    finally:
        rig.stop(api)
        rig.stop(worker)
        rig.tmp.cleanup()
