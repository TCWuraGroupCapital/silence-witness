"""Optional browser gate. Run with Python Playwright and Chrome installed."""
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


def exercise(page: Page) -> None:
    # 01: Signal timeline scenarios and keyboard navigation
    for label, title in (
        ("Agent stopped", "Investigate"),
        ("Sleep on Wi-Fi", "Sleep"),
        ("Shutdown", "Insufficient"),
        ("Off-site", "Agent reporting"),
    ):
        page.get_by_role("button", name=label, exact=True).click()
        assert page.locator("#decision").inner_text().startswith(title)
    page.get_by_role("button", name="Agent stopped").click()
    page.locator("#clock").fill("65")
    assert page.inner_text("#decision") == "Both signals present"
    page.locator("#clock").press("ArrowRight")
    assert page.inner_text("#decision") == "Investigate the gap"
    page.locator("#clock").press("Home")
    assert page.locator("#time").inner_text() == "00:00"
    page.locator("#clock").press("End")
    assert page.locator("#time").inner_text() == "23:50"

    # 02: Benchmark witness toggle, grouped bars, and matched-FA curve
    assert page.locator("#chart-benchmark-bars svg rect").count() >= 16
    page.click("#btn-peers")
    assert "0.0% across" in page.inner_text("#bench-callout")
    page.click("#btn-router")
    page.locator('button[data-sweep="router"]').click()
    assert "Router witness" in page.inner_text("#fa-sweep-note")
    page.locator('button[data-sweep="device"]').click()
    assert page.locator("#chart-fa-tradeoff svg path").count() == 3

    # 03: Device check sweep and sensitivity chart
    assert "41.7%" in page.inner_text("#presence-result")
    assert page.locator("#chart-presence-sweep svg path").count() == 4
    for button in page.locator("#presence button").all():
        button.click()
        assert button.get_attribute("aria-pressed") == "true"
        assert page.locator("#presence-tbody tr").count() == 5

    # 04: Local model heatmap (168 cells, role="group"), extended hours, and calculator
    assert page.locator("#chart-heatmap svg").get_attribute("role") == "group"
    assert page.locator("#chart-heatmap svg .hm-cell").count() == 168
    page.locator('button[data-hm-sched="standard"]').click()
    page.locator('button[data-hm-role="laptop"]').click()
    assert "Laptop" in page.inner_text("#heatmap-readout")
    page.locator("#chart-heatmap svg .hm-cell").first.click()
    assert "Mon 00:00" in page.inner_text("#heatmap-readout")
    assert "76.9%" in page.inner_text("#extended-callout")
    assert "91.0%" in page.inner_text("#extended-callout")
    page.locator("#calc-sites").fill("10")
    assert page.inner_text("#stat-total-devs") == "50"
    page.locator('button[data-anchor="daily"]').click()
    assert "365" in page.inner_text("#stat-anchors")

    # 05: Tamper lab (chain, proof, and model-bound checkpoint + Merkle tree)
    assert page.locator("#merkle-tree-svg svg rect").count() >= 10
    first_sib = page.locator("#proof-list li").first.inner_text().split("] ", 1)[1][:10]
    assert first_sib in page.locator("#merkle-tree-svg").inner_text()
    assert page.inner_text("#live-root") == page.inner_text("#anchored-root")
    assert page.inner_text("#live-model-hash") == page.inner_text("#anchored-model-hash")
    assert page.inner_text("#live-cp-hash") == page.inner_text("#anchored-cp-hash")
    assert page.text_content("#model-badge") == "Checkpoint intact"
    assert page.inner_text("#anchor-hash") == page.inner_text("#anchored-cp-hash")
    assert page.text_content("#anchor-badge") in ("Pending Bitcoin confirmation",) or page.text_content("#anchor-badge").startswith("Confirmed")
    assert page.get_attribute("#anchor-download", "href") == "anchor/checkpoint.ots"

    page.click("#btn-tamper-model")
    assert page.text_content("#model-badge") == "Model tampered"
    assert page.text_content("#chain-badge") == "Chain intact"
    assert page.inner_text("#live-root") == page.inner_text("#anchored-root")
    assert page.inner_text("#live-cp-hash") != page.inner_text("#anchored-cp-hash")
    page.click("#btn-restore-chain")
    assert page.text_content("#model-badge") == "Checkpoint intact"

    page.click("#btn-tamper-slot")
    assert page.text_content("#proof-badge") == "Root diverged"
    page.click("#btn-restore-chain")
    page.click("#btn-tamper-proof")
    assert page.text_content("#proof-badge") == "Proof rejected"
    page.click("#btn-tamper-proof")
    page.locator(".slot-input").first.fill("")
    assert page.text_content("#proof-badge") == "Invalid input"
    assert page.text_content("#model-badge") == "Invalid input"
    tabs = page.locator("#device-tabs button")
    tabs.nth(1).click()
    assert tabs.nth(1).evaluate("button => button === document.activeElement")
    assert page.text_content("#chain-badge") == "Chain intact"
    assert page.text_content("#proof-badge") == "Invalid input"
    tabs.first.click()
    assert page.locator(".slot-input").first.get_attribute("aria-invalid") == "true"
    page.click("#btn-restore-chain")
    assert page.text_content("#proof-badge") == "Proof verified"

    # 06: External evidence charts, filter, and Pyramid of Pain
    assert page.locator("#chart-ev-oaic svg").count() == 1
    assert page.locator("#chart-ev-trm svg").count() == 1
    assert page.locator("#chart-ev-median svg").count() == 1
    page.locator('button[data-ev-filter="t1"]').click()
    assert page.locator("#ev-topic-2").is_hidden()
    assert page.locator("#ev-topic-1").is_visible()
    for poly in page.locator(".pyramid-tier").all():
        assert poly.get_attribute("aria-label")
    page.locator('[data-pyr="artefacts"]').click()
    assert "heartbeat" in page.inner_text("#pyramid-readout").lower()
    page.locator('button[data-ev-filter="all"]').click()

    # Theme toggle (light <-> dark)
    page.click("#btn-theme")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    page.click("#btn-theme")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "light"

    # Missing dataset error recovery states
    for asset, selector in (
        ("presence_data", "#presence-error"),
        ("drift_data", "#drift-error"),
        ("results_data", "#error-host"),
    ):
        page.route(f"**/{asset}.js", lambda route: route.abort())
        page.reload()
        assert page.is_visible(selector), asset
        assert page.is_visible("#decision"), asset
        page.unroute(f"**/{asset}.js")


def run(path: Path) -> None:
    with sync_playwright() as engine:
        browser = engine.chromium.launch(channel="chrome")
        page = browser.new_page(reduced_motion="reduce")
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(path.resolve().as_uri())
        out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
        for width in (1366, 940, 768, 375, 320):
            page.set_viewport_size({"width": width, "height": 980})
            if out_dir is not None:
                page.screenshot(path=str(out_dir / f"{width}.png"))
            overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert overflow <= 0, f"horizontal overflow {overflow}px at width {width}"
            imgs_ok = page.evaluate(
                "Array.from(document.querySelectorAll('img')).every(i => i.complete && i.naturalWidth > 0)"
            )
            assert imgs_ok, f"broken image at width {width}"
        for width in (1366, 320):
            page.set_viewport_size({"width": width, "height": 980})
            page.reload()
            exercise(page)
        if out_dir is not None:
            page.set_viewport_size({"width": 1366, "height": 900})
            page.goto(path.resolve().as_uri())
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(out_dir / "full_light.png"), full_page=True)
            page.screenshot(path=str(out_dir / "1366.png"))
            page.click("#btn-theme")
            page.click("#btn-tamper-model")
            page.locator("#tamper-lab").scroll_into_view_if_needed()
            page.screenshot(path=str(out_dir / "tamper_dark.png"))
        assert not errors, errors
        browser.close()
        print("Browser gate passed")


if __name__ == "__main__":
    run(Path(sys.argv[1] if len(sys.argv) > 1 else "simulator.html"))
