"""Take pictures of the dashboard for the README. Run dashboard.py first.

GitHub cannot run a dashboard inside a README, so the README shows these pictures.
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE_PATH = Path("site")

# Picture name and the part of the page it shows. Part 0 is the header
PARTS = {"performance": 0, "risk": 1, "alpha": 2, "holdings": 3, "models": 4}

# Buttons and links do not work in a picture, so they are hidden
HIDE = "nav a, .bar, #sl, .pre { display: none !important }"

# Put the weight results where the sliders were, and drop words that ask for a click
TIDY = """() => {
    const [left, right] = document.querySelectorAll('section')[0].querySelectorAll('.two > div');
    left.querySelector('h2').textContent = 'Portfolio against equal weights';
    left.querySelector('.sub').textContent = 'Same ten stocks, rebalanced each January';
    left.append(document.getElementById('cmp'), document.getElementById('say'));
    right.querySelector('h2').removeAttribute('style');
    document.querySelectorAll('.cmp tr').forEach(row => row.children[1].remove());
    document.querySelectorAll('.sub').forEach(p => {
        p.textContent = p.textContent.replace('Select a column heading to sort. ', '');
    });
    document.querySelectorAll('#tb button').forEach(b => { b.textContent = b.textContent.replace(/ [↓↑]/, ''); });
}"""


def main():
    page_address = (SITE_PATH / "index.html").resolve().as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        # Twice the pixels keeps the text sharp
        page = browser.new_page(viewport={"width": 1000, "height": 900}, device_scale_factor=2)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(page_address)
        page.add_style_tag(content=HIDE)
        page.evaluate(TIDY)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)

        parts = page.locator(".band")
        for name, number in PARTS.items():
            parts.nth(number).screenshot(path=SITE_PATH / f"{name}.png")
        # The picture that LinkedIn shows next to a link
        page.screenshot(path=SITE_PATH / "preview.png", clip={"x": 0, "y": 0, "width": 1000, "height": 523})
        browser.close()

    if errors:
        raise RuntimeError(f"The dashboard has an error: {errors}")
    print("Pictures written to:", SITE_PATH)


if __name__ == "__main__":
    main()
