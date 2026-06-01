import asyncio
from playwright.async_api import async_playwright

URL = "https://www.airbnb.ca/s/cntowe/homes?refinement_paths%5B%5D=%2Fhomes&date_picker_type=calendar&checkin=2026-06-15&checkout=2026-06-16&search_type=search_query"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            )
        )
        page = await context.new_page()
        page.set_default_timeout(60000)

        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)

        try:
            await page.wait_for_selector(
                '[data-testid="listing-card-name"]',
                timeout=30000,
            )
        except Exception:
            print("Listing selector did not appear before timeout; saving current HTML anyway.")

        await page.mouse.wheel(0, 3000)
        await page.wait_for_timeout(5000)

        html = await page.content()

        with open("airbnb_rendered.html", "w", encoding="utf-8") as f:
            f.write(html)

        print(f"Saved {len(html):,} characters to airbnb_rendered.html")
        print(
            "Found listing-card-name in HTML:",
            "listing-card-name" in html,
        )

        await browser.close()

asyncio.run(main())
