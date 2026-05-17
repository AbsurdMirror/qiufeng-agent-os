from typing import Annotated, cast
from pathlib import Path
import time
from pydantic import Field
from playwright.async_api import async_playwright, Page

from src.qfaos import qfaos_pytool
from src.domain.types import Serializable

@qfaos_pytool(id="browser_use")
async def browser_use(
    url: Annotated[str, Field(description="目标网页 URL")],
    actions: Annotated[list[dict[str, object]] | None, Field(description="要执行的操作序列 (如 goto, click, fill, press, wait, screenshot)", default=None)] = None,
    headless: Annotated[bool, Field(description="是否开启无头模式", default=True)] = True,
    browser_type: Annotated[str, Field(description="浏览器类型: chromium, firefox, webkit", default="chromium")] = "chromium",
    screenshot_dir: Annotated[str, Field(description="截图保存目录", default="tests/artifacts/browser_playwright")] = "tests/artifacts/browser_playwright",
    extract_text: Annotated[bool, Field(description="是否提取页面文本", default=True)] = True,
    extract_dom: Annotated[bool, Field(description="是否提取 DOM 内容", default=False)] = False,
    extract_links: Annotated[bool, Field(description="是否提取页面链接", default=True)] = True,
    max_text_chars: Annotated[int, Field(description="提取文本的最大字符数", default=8000)] = 8000,
    max_dom_chars: Annotated[int, Field(description="提取 DOM 的最大字符数", default=8000)] = 8000,
    max_links: Annotated[int, Field(description="提取链接的最大数量", default=30)] = 30,
    wait_ms: Annotated[int, Field(description="页面加载后的额外等待时间(毫秒)", default=0)] = 0,
) -> dict[str, Serializable]:
    """
    使用 Playwright 驱动浏览器访问网页并执行操作。
    支持截图、文本提取、DOM 提取及链接提取。
    """
    screenshot_root = Path(screenshot_dir)
    screenshot_root.mkdir(parents=True, exist_ok=True)
    screenshot_path = str(screenshot_root / f"screenshot_{int(time.time())}.png")

    url_before = url
    url_after = ""
    title_after = ""
    page_text = ""
    dom_summary = ""
    links: list[dict[str, str]] = []
    blocked_by_captcha = False
    block_reason = ""

    async with async_playwright() as p:
        # 选择浏览器引擎
        if browser_type == "firefox":
            browser = await p.firefox.launch(headless=headless)
        elif browser_type == "webkit":
            browser = await p.webkit.launch(headless=headless)
        else:
            browser = await p.chromium.launch(headless=headless)
            
        context = await browser.new_context()
        opened_pages: list[Page] = []
        context.on("page", lambda new_page: opened_pages.append(new_page))
        page = await context.new_page()

        if actions:
            await _run_actions(page=page, actions=actions, default_screenshot_path=screenshot_path)
        else:
            _ = await page.goto(url, wait_until="domcontentloaded")
            if wait_ms > 0:
                await page.wait_for_timeout(wait_ms)
            _ = await page.screenshot(path=screenshot_path, full_page=True)

        # 如果操作过程中打开了新页面，切换到最后一个
        if opened_pages:
            page = opened_pages[-1]

        url_after = page.url
        title_after = await page.title()

        if extract_text:
            page_text = (await _safe_body_text(page))[:max_text_chars]
        if extract_dom:
            dom_summary = (await page.content())[:max_dom_chars]
        if extract_links:
            links = await _safe_links(page, limit=max_links)
            
        blocked_by_captcha, block_reason = _detect_block(title=title_after, text=page_text)

        await context.close()
        await browser.close()

    return {
        "url_before": url_before,
        "url_after": url_after,
        "title": title_after,
        "screenshot_path": screenshot_path,
        "page_text": page_text,
        "dom_summary": dom_summary,
        "links": cast(list[Serializable], links),
        "blocked_by_captcha": blocked_by_captcha,
        "block_reason": block_reason,
    }

async def _run_actions(page: Page, actions: list[dict[str, object]], default_screenshot_path: str) -> None:
    """执行一系列浏览器操作"""
    for action in actions:
        action_type = str(action.get("type", "")).strip().lower()
        if action_type == "goto":
            url = str(action.get("url", "")).strip()
            if url:
                _ = await page.goto(url, wait_until="domcontentloaded")
        elif action_type == "click":
            selector = action.get("selector")
            if selector:
                await page.click(str(selector))
        elif action_type == "fill":
            selector = action.get("selector")
            text = action.get("text")
            if selector:
                await page.fill(str(selector), str(text) if text is not None else "")
        elif action_type == "press":
            key = action.get("key")
            selector = action.get("selector")
            if key:
                if selector:
                    await page.press(str(selector), str(key))
                else:
                    await page.keyboard.press(str(key))
        elif action_type == "wait":
            wait_val = action.get("wait_ms", 0)
            try:
                ms = int(str(wait_val))
            except (ValueError, TypeError):
                ms = 0
            if ms > 0:
                await page.wait_for_timeout(ms)
        elif action_type == "screenshot":
            path = action.get("path")
            _ = await page.screenshot(path=str(path) if path else default_screenshot_path, full_page=True)

async def _safe_body_text(page: Page) -> str:
    """安全地提取页面 body 文本"""
    try:
        return await page.inner_text("body")
    except Exception:
        return ""

async def _safe_links(page: Page, limit: int) -> list[dict[str, str]]:
    """安全地提取页面链接"""
    if limit <= 0:
        return []
    try:
        # 在浏览器上下文中执行 JS 提取链接
        eval_result = cast(object, await page.eval_on_selector_all(
            "a[href]",
            "(els, limit) => els.slice(0, limit).map(e => ({href: e.href, text: (e.innerText||'').trim()}))",
            limit,
        ))
        if isinstance(eval_result, list):
            links: list[dict[str, str]] = []
            for item in cast(list[object], eval_result):
                if isinstance(item, dict):
                    links.append({
                        "href": str(cast(dict[str, object], item).get("href", "")),
                        "text": str(cast(dict[str, object], item).get("text", ""))
                    })
            return links
    except Exception:
        pass
    return []

def _detect_block(title: str, text: str) -> tuple[bool, str]:
    """检测是否被验证码拦截"""
    haystack = f"{title}\n{text}".lower()
    keywords = [
        "安全验证", "验证码", "captcha", "verify you are human", "robot",
        "人机验证", "security check", "reCAPTCHA", "滑动验证"
    ]
    for keyword in keywords:
        if keyword.lower() in haystack:
            return True, keyword
    return False, ""
