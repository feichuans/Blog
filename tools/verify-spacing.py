"""Automated layout and spacing regression checks for the blog.

Usage:
  /opt/homebrew/opt/python@3.13/bin/python3.13 tools/verify-spacing.py
  /opt/homebrew/opt/python@3.13/bin/python3.13 tools/verify-spacing.py --base-url http://localhost:4321
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, asdict
from urllib.parse import quote

from playwright.async_api import async_playwright

DEFAULT_BASE_URL = "http://localhost:4321"
SAMPLE_POST = "/blogs/02-projects/eyrie/buffin-assistant-过程区折叠设计"

ROUTES = [
    "/",
    "/blogs",
    SAMPLE_POST,
    "/about",
    "/friends",
    "/labs",
    "/tools",
    "/components/",
]

VIEWPORTS = [
    ("desktop", 1440, 900),
    ("tablet", 768, 1024),
    ("mobile", 390, 844),
    ("narrow", 320, 568),
]


@dataclass
class Failure:
    route: str
    viewport: str
    check: str
    detail: str


async def inspect_page(page, base_url: str, route: str, vp_name: str, width: int, height: int) -> list[Failure]:
    failures: list[Failure] = []
    encoded_route = quote(route, safe="/%")
    url = f"{base_url.rstrip('/')}{encoded_route}"

    # Abort external requests (analytics, font CDNs) so tests are fast and deterministic.
    await page.route("**/*", lambda route_req: (
        route_req.continue_()
        if route_req.request.url.startswith(base_url.rstrip("/")) or route_req.request.url.startswith("data:") or route_req.request.url.startswith("blob:")
        else route_req.abort()
    ))
    await page.goto(url, wait_until="domcontentloaded", timeout=15000)
    # Wait for client-hydrated nav controls (presence, chat, and article reader controls).
    await page.wait_for_selector(".sm-toggle", state="visible", timeout=5000)
    try:
        await page.wait_for_selector(".presence-toggle", state="visible", timeout=3500)
    except Exception:
        pass
    try:
        await page.wait_for_selector(".chat-trigger", state="visible", timeout=2000)
    except Exception:
        pass
    if route == SAMPLE_POST:
        try:
            await page.wait_for_selector(".reader-ctrl-toggle", state="visible", timeout=3500)
        except Exception:
            pass
    await page.wait_for_timeout(200)

    # Ensure intro overlay on homepage does not block measurement of header/layout.
    if route == "/":
        await page.evaluate(
            """() => {
                document.documentElement.dataset.introEnded = 'true';
                document.documentElement.removeAttribute('data-intro-active');
                window.dispatchEvent(new Event('Intro:end'));
            }"""
        )
        await page.wait_for_timeout(200)

    data = await page.evaluate(
        """(route) => {
            const rectOf = (el) => {
                if (!el) return null;
                const r = el.getBoundingClientRect();
                const cs = getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) {
                    return null;
                }
                if (r.width === 0 || r.height === 0) return null;
                return {
                    left: r.left,
                    top: r.top,
                    right: r.right,
                    bottom: r.bottom,
                    width: r.width,
                    height: r.height,
                };
            };

            const vpMeta = document.querySelector('meta[name="viewport"]')?.getAttribute('content') || '';
            const docOverflow = document.documentElement.scrollWidth - window.innerWidth;
            const scroller = document.querySelector('.smooth-wrapper');
            const scrollerOverflow = scroller ? scroller.scrollWidth - scroller.clientWidth : 0;
            const scrollerScrollPadTop = scroller ? parseFloat(getComputedStyle(scroller).scrollPaddingTop) || 0 : 0;
            const htmlScrollPadTop = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
            const siteGutterRaw = getComputedStyle(document.documentElement).getPropertyValue('--site-gutter').trim();

            const logo = document.querySelector('.sm-logo');
            const logoRect = rectOf(logo);

            const controlSelectors = [
                ['theme-toggle', '#site-theme-toggle'],
                ['reader-ctrl', '.reader-ctrl-toggle'],
                ['chat-trigger', '.chat-trigger'],
                ['presence-toggle', '.presence-toggle'],
                ['menu-toggle', '.sm-toggle'],
            ];
            const controlChecks = controlSelectors.map(([name, sel]) => {
                const el = document.querySelector(sel);
                if (!el) return { name, exists: false, visible: false, rect: null, covered: false, hitDesc: null };
                const r = el.getBoundingClientRect();
                const cs = getComputedStyle(el);
                const visible = cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0 && r.width > 0 && r.height > 0;
                if (!visible) return { name, exists: true, visible: false, rect: null, covered: false, hitDesc: null };
                const cx = r.left + r.width / 2;
                const cy = r.top + r.height / 2;
                const hit = document.elementFromPoint(cx, cy);
                const covered = Boolean(hit && hit !== el && !el.contains(hit));
                const hitDesc = hit ? `${hit.tagName.toLowerCase()}.${String(hit.className?.baseVal ?? hit.className ?? '').slice(0, 32)}` : null;
                return {
                    name,
                    exists: true,
                    visible: true,
                    rect: { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height },
                    covered,
                    hitDesc,
                };
            });
            const controls = controlChecks.filter((item) => item.rect !== null);

            const header = document.querySelector('.staggered-menu-header');
            const headerRect = rectOf(header);
            const headerPad = header ? {
                left: parseFloat(getComputedStyle(header).paddingLeft) || 0,
                right: parseFloat(getComputedStyle(header).paddingRight) || 0,
                top: parseFloat(getComputedStyle(header).paddingTop) || 0,
            } : null;

            const h1 = document.querySelector('h1');
            const h1Rect = rectOf(h1);

            // Primary shell padding/margin check
            const shell = document.querySelector('.site-shell, .labs-page, .paper-container, .tools-shell');
            const shellInfo = shell ? {
                className: shell.className,
                rect: rectOf(shell),
                padLeft: parseFloat(getComputedStyle(shell).paddingLeft) || 0,
                padRight: parseFloat(getComputedStyle(shell).paddingRight) || 0,
            } : null;

            // Fixed-height clipping checks on /about arrow cards
            const arrowClips = Array.from(document.querySelectorAll('.arrow-card')).map((el) => ({
                text: (el.textContent || '').trim().slice(0, 32),
                clientH: el.clientHeight,
                scrollH: el.scrollHeight,
                overflowY: el.scrollHeight - el.clientHeight,
                hasFixedHeight: getComputedStyle(el).height === '70px' && getComputedStyle(el).minHeight === '0px',
            }));

            // Labs card gap check
            const labCard = document.querySelector('.lab-card');
            const labCardInfo = labCard ? {
                gap: parseFloat(getComputedStyle(labCard).columnGap) || 0,
                contentMinW: (() => {
                    const c = labCard.querySelector('.lab-card-content');
                    return c ? getComputedStyle(c).minWidth : null;
                })(),
            } : null;

            // Reader checks on blog post pages
            const readerTitle = rectOf(document.querySelector('.reader-title'));
            const readerCtrl = rectOf(document.querySelector('.reader-ctrl-toggle'));
            const readerCenterCol = document.querySelector('.reader-article')?.parentElement;
            const readerCenterMinW = readerCenterCol ? getComputedStyle(readerCenterCol).minWidth : null;
            const readerArticle = document.querySelector('.reader-article');
            const readerArticleRect = rectOf(readerArticle);
            const readerArticlePad = readerArticle ? {
                left: parseFloat(getComputedStyle(readerArticle).paddingLeft) || 0,
                right: parseFloat(getComputedStyle(readerArticle).paddingRight) || 0,
            } : null;

            // Components showcase checks
            const showcasePreview = document.querySelector('[data-showcase-preview]')
                || document.querySelector('.rounded-\\\\[45px\\\\]');
            const showcasePreviewRect = rectOf(showcasePreview);
            const descToggle = document.querySelector('button[aria-label*="description"]');
            const descToggleRect = rectOf(descToggle);

            // Scroll island open bounds check (done separately if present)
            const hasScrollIsland = Boolean(document.querySelector('[data-scroll-island]'));

            // Footer check
            const footer = document.querySelector('footer');
            const footerContent = document.querySelector('.footer-content');
            const footerInfo = footer && footerContent ? {
                footerWidth: footer.getBoundingClientRect().width,
                docWidth: window.innerWidth,
                padLeft: parseFloat(getComputedStyle(footerContent).paddingLeft) || 0,
                padRight: parseFloat(getComputedStyle(footerContent).paddingRight) || 0,
            } : null;

            // Compute actual --site-gutter px via probe element
            const probe = document.createElement('div');
            probe.style.position = 'fixed';
            probe.style.visibility = 'hidden';
            probe.style.width = 'var(--site-gutter)';
            document.body.appendChild(probe);
            const siteGutterPx = probe.getBoundingClientRect().width;
            probe.remove();

            // Outer-wider / inner-narrow (外宽内窄) proximity checks
            const px = (v) => parseFloat(v) || 0;
            const cs = (el) => getComputedStyle(el);
            const hierarchy = [];
            const checkRatio = (label, outerEl, outerProp, innerEl, innerProp, minRatio) => {
                if (!outerEl || !innerEl) return;
                const outerVal = outerProp === 'paddingBlock'
                    ? px(cs(outerEl).paddingTop) + px(cs(outerEl).paddingBottom)
                    : px(cs(outerEl)[outerProp]);
                const innerVal = innerProp === 'paddingBlock'
                    ? px(cs(innerEl).paddingTop) + px(cs(innerEl).paddingBottom)
                    : px(cs(innerEl)[innerProp]);
                if (innerVal <= 0) return;
                hierarchy.push({ label, outer: outerVal, inner: innerVal, minRatio });
            };

            const siteHeader = document.querySelector('.site-header');
            checkRatio('site-header (mb / gap)', siteHeader, 'marginBottom', siteHeader, 'rowGap', 2.0);

            const blogLink = document.querySelector('.blog-item .post-link');
            const blogMeta = blogLink?.querySelector('.post-meta');
            checkRatio('blog-item (sep / meta mb)', blogLink, 'paddingBlock', blogMeta, 'marginBottom', 2.0);

            const rTitle = document.querySelector('.reader-title');
            const rMeta = document.querySelector('.reader-meta');
            checkRatio('reader (meta mb / title mb)', rMeta, 'marginBottom', rTitle, 'marginBottom', 2.0);
            const rH2 = document.querySelector('.reader-article h2');
            checkRatio('reader h2 (mt / mb)', rH2, 'marginTop', rH2, 'marginBottom', 2.0);
            const rP = document.querySelector('.reader-article p');
            if (rH2 && rP) {
                const h2Mb = px(cs(rH2).marginBottom);
                const pMb = px(cs(rP).marginBottom);
                if (h2Mb > pMb + 0.5) {
                    hierarchy.push({ label: 'reader h2 mb <= p mb', outer: pMb, inner: h2Mb, minRatio: 1.0 });
                }
            }

            const paperFlow = document.querySelector('.paper-flow');
            const paperSec = paperFlow?.querySelector('.paper-section');
            checkRatio('about (flow gap / section gap)', paperFlow, 'rowGap', paperSec, 'rowGap', 2.0);
            checkRatio('about (flow mt / section gap)', paperFlow, 'marginTop', paperSec, 'rowGap', 1.25);
            const expList = paperFlow?.querySelector('.experience-list');
            const expArt = expList?.querySelector('article');
            checkRatio('about experience (item gap / article mt)', expList, 'rowGap', expArt, 'marginTop', 2.0);
            const arrowList = paperFlow?.querySelector('.arrow-list');
            const arrowCard = arrowList?.querySelector('.arrow-card');
            checkRatio('about arrow (card gap / padTop)', arrowList, 'rowGap', arrowCard, 'paddingTop', 1.5);
            const connSec = paperFlow?.querySelector('.connect-section');
            const connLinks = paperFlow?.querySelector('.connect-links');
            checkRatio('about connect (sec gap / links gap)', connSec, 'rowGap', connLinks, 'columnGap', 2.0);

            const labsHeader = document.querySelector('.labs-header');
            const labsP = labsHeader?.querySelector('p');
            checkRatio('labs-header (mb / h1-p mt)', labsHeader, 'marginBottom', labsP, 'marginTop', 2.0);
            const labsGrid = document.querySelector('.labs-grid');
            const labCardEl = document.querySelector('.lab-card');
            checkRatio('labs (grid gap / card padTop)', labsGrid, 'rowGap', labCardEl, 'paddingTop', 1.5);
            const labTags = labCardEl?.querySelector('.lab-tags');
            checkRatio('labs (card padTop / tags mt)', labCardEl, 'paddingTop', labTags, 'marginTop', 1.25);
            checkRatio('labs (tags mt / tag gap)', labTags, 'marginTop', labTags, 'columnGap', 1.5);

            const toolsShell = document.querySelector('.tools-shell');
            const toolsH1 = toolsShell?.querySelector('h1');
            const toolsGrid = toolsShell?.querySelector('.grid');
            const toolBtn = toolsShell?.querySelector('.app-icon');
            checkRatio('tools (h1 mb / grid gap)', toolsH1, 'marginBottom', toolsGrid, 'rowGap', 2.0);
            checkRatio('tools (grid gap / btn padTop)', toolsGrid, 'rowGap', toolBtn, 'paddingTop', 1.5);
            checkRatio('tools (btn padTop / btn gap)', toolBtn, 'paddingTop', toolBtn, 'rowGap', 1.5);

            const footerGrid = document.querySelector('footer .grid');
            checkRatio('footer (grid mb / grid gap)', footerGrid, 'marginBottom', footerGrid, 'rowGap', 1.5);

            return {
                vpMeta,
                docOverflow,
                scrollerOverflow,
                scrollerScrollPadTop,
                htmlScrollPadTop,
                siteGutterRaw,
                siteGutterPx,
                logoRect,
                controls,
                controlChecks,
                headerRect,
                headerPad,
                h1Rect,
                shellInfo,
                arrowClips,
                labCardInfo,
                readerTitle,
                readerCtrl,
                readerCenterMinW,
                readerArticleRect,
                readerArticlePad,
                showcasePreviewRect,
                descToggleRect,
                hasScrollIsland,
                footerInfo,
                hierarchy,
            };
        }""",
        route,
    )

    vp_tag = f"{vp_name}({width}x{height})"

    # 1. viewport-fit=cover
    if "viewport-fit=cover" not in data["vpMeta"]:
        failures.append(Failure(route, vp_tag, "viewport-fit", f"missing viewport-fit=cover in {data['vpMeta']!r}"))

    # 2. Horizontal overflow
    if data["docOverflow"] > 1:
        failures.append(Failure(route, vp_tag, "doc-overflow", f"document horizontal overflow: {data['docOverflow']:.1f}px"))
    if data["scrollerOverflow"] > 1:
        failures.append(Failure(route, vp_tag, "scroller-overflow", f".smooth-wrapper horizontal overflow: {data['scrollerOverflow']:.1f}px"))

    # 3. Header controls presence, visibility, hit-test (not covered), collision & viewport bounds
    required_controls = ["presence-toggle", "chat-trigger", "menu-toggle"]
    required_controls.append("reader-ctrl" if route == SAMPLE_POST else "theme-toggle")
    checks_by_name = {c["name"]: c for c in data["controlChecks"]}
    for req_name in required_controls:
        chk = checks_by_name.get(req_name)
        if not chk or not chk["exists"] or not chk["visible"]:
            failures.append(Failure(route, vp_tag, "control-missing", f"required control {req_name} is missing or hidden"))
        elif chk["covered"]:
            failures.append(Failure(route, vp_tag, "control-covered", f"required control {req_name} is covered by {chk['hitDesc']}"))

    controls = data["controls"]
    for i, a in enumerate(controls):
        ar = a["rect"]
        if ar["left"] < -0.5 or ar["right"] > width + 0.5 or ar["top"] < -0.5:
            failures.append(Failure(route, vp_tag, "header-bounds", f"{a['name']} out of viewport: {ar}"))
        if data["logoRect"]:
            lr = data["logoRect"]
            overlap_x = min(ar["right"], lr["right"]) - max(ar["left"], lr["left"])
            overlap_y = min(ar["bottom"], lr["bottom"]) - max(ar["top"], lr["top"])
            if overlap_x > 1 and overlap_y > 1:
                failures.append(Failure(route, vp_tag, "logo-overlap", f"{a['name']} overlaps .sm-logo ({overlap_x:.1f}x{overlap_y:.1f}px)"))
        for b in controls[i + 1 :]:
            br = b["rect"]
            overlap_x = min(ar["right"], br["right"]) - max(ar["left"], br["left"])
            overlap_y = min(ar["bottom"], br["bottom"]) - max(ar["top"], br["top"])
            if overlap_x > 0.5 and overlap_y > 0.5:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "control-overlap",
                        f"{a['name']} overlaps {b['name']} ({overlap_x:.1f}x{overlap_y:.1f}px)",
                    )
                )
            elif overlap_y > 0.5:
                # Same horizontal row: check clearance
                gap = max(br["left"] - ar["right"], ar["left"] - br["right"])
                if 0 <= gap < 8:
                    failures.append(
                        Failure(
                            route,
                            vp_tag,
                            "control-gap",
                            f"{a['name']} and {b['name']} gap is only {gap:.1f}px (expected >= 8px)",
                        )
                    )

    # 4. Header-to-content clearance (skip floating-overlay / full-bleed routes)
    content_routes = {"/blogs", SAMPLE_POST, "/about", "/labs", "/tools"}
    if route in content_routes and data["logoRect"] and data["h1Rect"]:
        clearance = data["h1Rect"]["top"] - data["logoRect"]["bottom"]
        if clearance < 16:
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "header-clearance",
                    f"h1.top ({data['h1Rect']['top']:.1f}) - logo.bottom ({data['logoRect']['bottom']:.1f}) = {clearance:.1f}px (expected >= 16px)",
                )
            )

    # 5. Unified horizontal gutter on content pages
    expected_gutter = data["siteGutterPx"]
    if route in {"/blogs", "/about", "/labs", "/tools"} and data["shellInfo"] and expected_gutter > 0:
        pl = data["shellInfo"]["padLeft"]
        pr = data["shellInfo"]["padRight"]
        if abs(pl - expected_gutter) > 2 or abs(pr - expected_gutter) > 2:
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "gutter-mismatch",
                    f"shell padding ({pl:.1f}/{pr:.1f}px) != --site-gutter ({expected_gutter:.1f}px)",
                )
            )

    if route == SAMPLE_POST:
        if data["readerArticlePad"] and expected_gutter > 0:
            pl = data["readerArticlePad"]["left"]
            pr = data["readerArticlePad"]["right"]
            if abs(pl - expected_gutter) > 2 or abs(pr - expected_gutter) > 2:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "gutter-mismatch",
                        f".reader-article padding ({pl:.1f}/{pr:.1f}px) != --site-gutter ({expected_gutter:.1f}px)",
                    )
                )
        if data["scrollerScrollPadTop"] < 80 and data["htmlScrollPadTop"] < 80:
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "scroll-padding",
                    f"scroll-padding-block-start missing (scroller={data['scrollerScrollPadTop']:.1f}px, html={data['htmlScrollPadTop']:.1f}px)",
                )
            )
        if data["readerCenterMinW"] == "auto":
            failures.append(
                Failure(route, vp_tag, "flex-min-width", ".reader-article parent flex column lacks min-width: 0")
            )
        # Verify ReaderControls panel opens cleanly inside viewport on every width
        if data["readerCtrl"]:
            await page.click(".reader-ctrl-toggle")
            await page.wait_for_timeout(150)
            panel_rect = await page.evaluate(
                """() => {
                    const p = document.querySelector('.reader-ctrl-panel');
                    if (!p) return null;
                    const r = p.getBoundingClientRect();
                    return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width };
                }"""
            )
            if not panel_rect:
                failures.append(Failure(route, vp_tag, "reader-panel-missing", "ReaderControls panel did not open on click"))
            elif panel_rect["left"] < 7.5 or panel_rect["right"] > width - 7.5:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "reader-panel-bounds",
                        f"ReaderControls panel overflows viewport: left={panel_rect['left']:.1f}, right={panel_rect['right']:.1f} on {width}px",
                    )
                )
            await page.click(".reader-ctrl-toggle")
            await page.wait_for_timeout(100)
        # Check scroll island open bounds
        if data["hasScrollIsland"]:
            open_rect = await page.evaluate(
                """() => {
                    const c = document.querySelector('[data-scroll-island-container]');
                    const i = document.querySelector('[data-scroll-island]');
                    if (!c || !i) return null;
                    c.dataset.islandPresence = 'visible';
                    c.style.opacity = '1';
                    c.style.transform = 'none';
                    i.setAttribute('data-scroll-island', 'open');
                    // Disable transition for immediate layout measurement
                    i.style.transition = 'none';
                    const r = i.getBoundingClientRect();
                    return { left: r.left, right: r.right, width: r.width, height: r.height };
                }"""
            )
            if open_rect and (open_rect["left"] < 7.5 or open_rect["right"] > width - 7.5):
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "scroll-island-bounds",
                        f"open scroll-island exceeds viewport margins: left={open_rect['left']:.1f}, right={open_rect['right']:.1f}, width={open_rect['width']:.1f} on {width}px",
                    )
                )

    # 6. About arrow cards
    if route == "/about":
        for card in data["arrowClips"]:
            if card["overflowY"] > 1:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "arrow-card-clip",
                        f".arrow-card clipped ({card['text']!r}): scrollH={card['scrollH']} > clientH={card['clientH']}",
                    )
                )
            elif card["hasFixedHeight"]:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "arrow-card-fixed-height",
                        f".arrow-card uses fixed height: 70px ({card['text']!r})",
                    )
                )

    # 7. Labs card gap and shrink
    if route == "/labs" and data["labCardInfo"]:
        if data["labCardInfo"]["gap"] < 12:
            failures.append(
                Failure(route, vp_tag, "lab-card-gap", f".lab-card gap is {data['labCardInfo']['gap']:.1f}px (expected >= 12px)")
            )
        if data["labCardInfo"]["contentMinW"] != "0px":
            failures.append(
                Failure(route, vp_tag, "lab-card-min-width", f".lab-card-content min-width is {data['labCardInfo']['contentMinW']} (expected 0px)")
            )

    # 8. Footer horizontal gutter alignment
    if data["footerInfo"] and expected_gutter > 0:
        fi = data["footerInfo"]
        if abs(fi["padLeft"] - expected_gutter) > 2 or abs(fi["padRight"] - expected_gutter) > 2:
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "footer-gutter",
                    f".footer-content padding ({fi['padLeft']:.1f}/{fi['padRight']:.1f}px) != --site-gutter ({expected_gutter:.1f}px)",
                )
            )

    # 9. Components showcase preview width, toggle bounds, and sidebar toggle vs logo
    if route == "/components/":
        await page.wait_for_timeout(300)
        comp = await page.evaluate(
            """() => {
                const preview = document.querySelector('[data-showcase-preview]')
                    || Array.from(document.querySelectorAll('div')).find((d) => d.className && String(d.className).includes('rounded-[45px]'));
                const toggle = document.querySelector('button[aria-label*="description"]');
                const sidebarToggle = document.querySelector('button[aria-label*="sidebar"]');
                const pr = preview ? preview.getBoundingClientRect() : null;
                const tr = toggle ? toggle.getBoundingClientRect() : null;
                const sr = sidebarToggle ? sidebarToggle.getBoundingClientRect() : null;
                return {
                    previewWidth: pr ? pr.width : null,
                    toggleRect: tr ? { left: tr.left, right: tr.right, top: tr.top } : null,
                    sidebarToggleRect: sr ? { left: sr.left, right: sr.right, top: sr.top, bottom: sr.bottom } : null,
                };
            }"""
        )
        if comp["previewWidth"] is not None and comp["previewWidth"] < min(260, width - 32):
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "showcase-preview-width",
                    f"preview width is only {comp['previewWidth']:.1f}px on {width}px viewport",
                )
            )
        if comp["toggleRect"] and (comp["toggleRect"]["left"] < 0 or comp["toggleRect"]["right"] > width):
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "showcase-desc-toggle-bounds",
                    f"description toggle out of viewport: {comp['toggleRect']} on {width}px",
                )
            )
        if comp["sidebarToggleRect"] and data["logoRect"]:
            sr = comp["sidebarToggleRect"]
            lr = data["logoRect"]
            overlap_x = min(sr["right"], lr["right"]) - max(sr["left"], lr["left"])
            overlap_y = min(sr["bottom"], lr["bottom"]) - max(sr["top"], lr["top"])
            if overlap_x > 0.5 and overlap_y > 0.5:
                failures.append(
                    Failure(
                        route,
                        vp_tag,
                        "showcase-sidebar-logo-overlap",
                        f"sidebar toggle overlaps .sm-logo ({overlap_x:.1f}x{overlap_y:.1f}px)",
                    )
                )

    # 10. Outer-wider / inner-narrow (外宽内窄) proximity hierarchy
    for h in data["hierarchy"]:
        ratio = h["outer"] / h["inner"] if h["inner"] > 0 else 999.0
        if ratio + 0.01 < h["minRatio"]:
            failures.append(
                Failure(
                    route,
                    vp_tag,
                    "outer-inner-ratio",
                    f"{h['label']}: outer={h['outer']:.1f}px / inner={h['inner']:.1f}px (ratio={ratio:.2f}, expected >= {h['minRatio']:.2f})",
                )
            )

    return failures


async def main() -> int:
    parser = argparse.ArgumentParser(description="Verify spacing and layout invariants across routes and viewports.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--json", action="store_true", help="Output failures as JSON")
    args = parser.parse_args()

    all_failures: list[Failure] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for vp_name, width, height in VIEWPORTS:
            context = await browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            for route in ROUTES:
                page = await context.new_page()
                try:
                    found = await inspect_page(page, args.base_url, route, vp_name, width, height)
                    all_failures.extend(found)
                except Exception as exc:
                    all_failures.append(Failure(route, f"{vp_name}({width}x{height})", "runtime-error", str(exc)))
                finally:
                    await page.close()
            await context.close()
        await browser.close()

    if args.json:
        print(json.dumps([asdict(f) for f in all_failures], ensure_ascii=False, indent=2))
    else:
        if not all_failures:
            print(f"PASS: {len(ROUTES)} routes × {len(VIEWPORTS)} viewports — 0 spacing failures.")
        else:
            print(f"FAIL: {len(all_failures)} spacing failures across {len(ROUTES)} routes × {len(VIEWPORTS)} viewports:\n")
            for f in all_failures:
                print(f"  [{f.check}] {f.route} @ {f.viewport}: {f.detail}")
    return 1 if all_failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
