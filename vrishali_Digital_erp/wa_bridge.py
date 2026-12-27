"""Persistent Edge/Chrome WhatsApp Web Auto-Attach Bridge (Async Playwright).

Uses playwright.async_api inside a single dedicated background asyncio loop
thread so Waitress/Flask/pytest never hit Sync-API-inside-asyncio errors and
the user keeps ONE persistent logged-in WhatsApp Web session across bills.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import threading
import time

import trial_manager


def get_wa_session_dir() -> str:
    d = os.path.join(trial_manager.get_data_dir(), "wa_web_session")
    os.makedirs(d, exist_ok=True)
    return d


def _connected_marker_path() -> str:
    return os.path.join(trial_manager.get_data_dir(), "wa_web_session", "wa_connected.json")


def mark_session_connected():
    try:
        p = _connected_marker_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"connected": True, "ts": int(time.time())}, f)
    except Exception:
        pass


def clear_session_connected():
    try:
        p = _connected_marker_path()
        if os.path.isfile(p):
            os.remove(p)
    except Exception:
        pass


def is_wa_session_initialized() -> bool:
    return os.path.isfile(_connected_marker_path())


def is_whatsapp_desktop_installed() -> bool:
    """Fast (<2ms) Windows check for installed WhatsApp Desktop (Store Appx or classic)."""
    if os.name != "nt":
        return False
    try:
        import glob
        import winreg
        for root, sub in (
            (winreg.HKEY_CLASSES_ROOT, r"whatsapp\shell\open\command"),
            (winreg.HKEY_CURRENT_USER, r"Software\Classes\whatsapp\shell\open\command"),
        ):
            try:
                with winreg.OpenKey(root, sub):
                    return True
            except OSError:
                pass
        if glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Packages\5319275A.WhatsAppDesktop_*")):
            return True
        if os.path.exists(os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe")):
            return True
    except Exception:
        pass
    return False


def _find_chromium_executable() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def _focus_wa_playwright_window():
    """Brings the Chromium/Edge window hosting WhatsApp Web to foreground on Windows."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        target_hwnd = 0

        def _cb(hwnd, _):
            nonlocal target_hwnd
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if "whatsapp" in buf.value.lower():
                target_hwnd = int(hwnd)
                return False
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
        if target_hwnd:
            if user32.IsIconic(target_hwnd):
                user32.ShowWindow(target_hwnd, 9)
            else:
                user32.ShowWindow(target_hwnd, 5)
            user32.BringWindowToTop(target_hwnd)
            user32.SetForegroundWindow(target_hwnd)
    except Exception:
        pass


class _WhatsAppBridgeWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._pw = None
        self._context = None
        self._page = None
        self._browser_open = False

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._thread is None or not self._thread.is_alive() or self._loop is None:
                self._ready.clear()
                self._thread = threading.Thread(target=self._run_loop, name="WAAsyncBridge", daemon=True)
                self._thread.start()
        self._ready.wait(timeout=10.0)
        return self._loop

    def _run_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._ready.set()
        loop.run_forever()

    def submit(self, coro_fn, *args, timeout: float = 65.0) -> dict:
        loop = self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(coro_fn(*args), loop)
        try:
            return fut.result(timeout=timeout)
        except Exception as e:
            return {"success": False, "message": str(e)}

    def status_snapshot(self) -> dict:
        return {
            "session_saved": is_wa_session_initialized(),
            "bridge_open": bool(self._browser_open),
            "app_installed": is_whatsapp_desktop_installed(),
        }

    async def _close_browser_quietly(self):
        if self._context is not None:
            try:
                await self._context.close()
            except Exception:
                pass
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._context = None
        self._page = None
        self._pw = None
        self._browser_open = False

    async def _ensure_page(self):
        from playwright.async_api import async_playwright

        if self._context is not None and self._page is not None:
            try:
                if not self._page.is_closed():
                    for extra in list(self._context.pages):
                        if extra is not self._page:
                            try:
                                await extra.close()
                            except Exception:
                                pass
                    self._browser_open = True
                    return self._page
            except Exception:
                await self._close_browser_quietly()

        self._pw = await async_playwright().start()
        exe = _find_chromium_executable()
        launch_kwargs = {
            "user_data_dir": get_wa_session_dir(),
            "headless": False,
            "viewport": {"width": 1220, "height": 800},
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        }
        if exe:
            launch_kwargs["executable_path"] = exe

        try:
            self._context = await self._pw.chromium.launch_persistent_context(**launch_kwargs)
        except Exception as e:
            await self._close_browser_quietly()
            _focus_wa_playwright_window()
            raise RuntimeError(f"WhatsApp Web window busy ya closed hai ({e}). Dobara try karein.")

        pages = self._context.pages
        self._page = pages[0] if pages else await self._context.new_page()
        for extra in pages[1:]:
            try:
                await extra.close()
            except Exception:
                pass
        self._browser_open = True
        return self._page

    async def _detect_login_state(self, page, max_wait: float = 15.0) -> str:
        """Returns 'logged_in', 'needs_qr', or 'loading'."""
        deadline = time.time() + max_wait
        while time.time() < deadline:
            try:
                if await page.locator("#pane-side, div[contenteditable='true'][data-tab='3'], [aria-label='Chat list']").count() > 0:
                    return "logged_in"
                if (
                    await page.locator("canvas[aria-label*='Scan' i], div[data-ref] canvas").count() > 0
                    or await page.locator("text=/Steps to log in|Log into WhatsApp Web|Link with phone number/i").count() > 0
                ):
                    return "needs_qr"
            except Exception:
                pass
            await asyncio.sleep(0.4)
        return "loading"

    async def _capture_qr_data_url(self, page) -> str:
        """Captures the live WhatsApp Web QR code <canvas> as a PNG data URL for inline display."""
        for sel in ("canvas[aria-label*='Scan' i]", "div[data-ref] canvas", "canvas"):
            loc = page.locator(sel)
            try:
                if await loc.count() > 0:
                    box = await loc.first.bounding_box()
                    if box and box.get("width", 0) >= 120:
                        png = await loc.first.screenshot(type="png", timeout=3500)
                        return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            except Exception:
                pass
        return ""

    async def _handle_connect(self) -> dict:
        try:
            page = await self._ensure_page()
        except ImportError:
            return {
                "success": False,
                "fallback": True,
                "message": "Playwright package installed nahi hai.",
            }
        except Exception as e:
            return {"success": False, "message": str(e)}

        if "web.whatsapp.com" not in (page.url or ""):
            await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=35000)

        state = await self._detect_login_state(page, max_wait=16.0)
        if state == "logged_in":
            mark_session_connected()
            return {
                "success": True,
                "logged_in": True,
                "session_saved": True,
                "bridge_open": True,
                "message": "WhatsApp mobile connect ho gaya hai! Ab har bill par Message + PDF direct attach honge.",
            }

        clear_session_connected()
        qr_url = await self._capture_qr_data_url(page)
        return {
            "success": False,
            "needs_qr": True,
            "session_saved": False,
            "bridge_open": True,
            "qr_data_url": qr_url,
            "message": "Apne phone ke WhatsApp me Linked Devices kholkar yeh QR code scan karein.",
        }

    async def _handle_check_login(self) -> dict:
        if self._page is None or self._page.is_closed():
            self._browser_open = False
            return {
                "success": True,
                "logged_in": False,
                "session_saved": is_wa_session_initialized(),
                "bridge_open": False,
            }
        state = await self._detect_login_state(self._page, max_wait=0.8)
        if state == "logged_in":
            mark_session_connected()
            return {
                "success": True,
                "logged_in": True,
                "session_saved": True,
                "bridge_open": True,
                "message": "WhatsApp Connected!",
            }
        if state == "needs_qr":
            clear_session_connected()
            qr_url = await self._capture_qr_data_url(self._page)
            return {
                "success": True,
                "logged_in": False,
                "needs_qr": True,
                "qr_data_url": qr_url,
                "session_saved": False,
                "bridge_open": True,
            }
        return {
            "success": True,
            "logged_in": False,
            "needs_qr": False,
            "session_saved": False,
            "bridge_open": True,
        }

    async def _handle_disconnect(self) -> dict:
        await self._close_browser_quietly()
        clear_session_connected()
        sdir = os.path.join(trial_manager.get_data_dir(), "wa_web_session")
        if os.path.isdir(sdir):
            shutil.rmtree(sdir, ignore_errors=True)
        return {
            "success": True,
            "session_saved": False,
            "bridge_open": False,
            "message": "WhatsApp disconnect ho gaya. Ab naya mobile number connect kar sakte hain.",
        }

    async def _attach_doc_file(self, page, pdf_path: str) -> bool:
        """Clicks Attach in WhatsApp Web and sets pdf_path via Document <input> or FileChooser."""
        attach_selectors = [
            "#main footer button[title*='Attach' i]",
            "#main footer button[aria-label*='Attach' i]",
            "#main footer [role='button'][aria-label*='Attach' i]",
            "footer button[title='Attach']",
            "footer button[aria-label='Attach']",
            "footer div[title='Attach'][role='button']",
            "footer span[data-icon='plus']",
            "footer span[data-icon='plus-rounded']",
            "footer span[data-icon='clip']",
            "footer span[data-icon='attach-menu-plus']",
        ]
        clicked_attach = False
        for sel in attach_selectors:
            loc = page.locator(sel)
            if await loc.count() > 0:
                try:
                    await loc.first.click(timeout=3000)
                    clicked_attach = True
                    break
                except Exception:
                    pass

        if not clicked_attach:
            return False

        # Plan A: Hidden <input type="file"> mounted by Attach popup
        deadline = time.time() + 3.5
        while time.time() < deadline:
            inputs = page.locator("input[type='file']")
            cnt = await inputs.count()
            if cnt > 0:
                chosen = None
                for i in range(cnt):
                    inp = inputs.nth(i)
                    try:
                        acc = ((await inp.get_attribute("accept")) or "").strip().lower()
                    except Exception:
                        acc = ""
                    if acc == "*" or ("image/" not in acc and "video/" not in acc):
                        chosen = inp
                        break
                if chosen is None:
                    chosen = inputs.first
                await chosen.set_input_files(pdf_path)
                return True
            await asyncio.sleep(0.2)

        # Plan B: Dynamic FileChooser triggered by clicking "Document" in attach menu
        for doc_sel in (
            "[role='menuitem']:has-text('Document')",
            "li:has-text('Document')",
            "span:has-text('Document')",
        ):
            doc_btn = page.locator(doc_sel)
            if await doc_btn.count() > 0:
                try:
                    async with page.expect_file_chooser(timeout=4000) as fc_info:
                        await doc_btn.first.click(timeout=3000)
                    fc = await fc_info.value
                    await fc.set_files(pdf_path)
                    return True
                except Exception:
                    pass
        return False

    async def _fill_preview_caption(self, page, caption: str):
        if not caption:
            return
        caption_selectors = [
            "div[contenteditable='true'][aria-placeholder*='caption' i]",
            "div[contenteditable='true'][aria-label*='caption' i]",
            "div[contenteditable='true'][data-lexical-editor='true']",
            "div[contenteditable='true'][data-tab]",
        ]
        target = None
        for sel in caption_selectors:
            loc = page.locator(sel)
            cnt = await loc.count()
            for i in range(cnt - 1, -1, -1):
                cand = loc.nth(i)
                try:
                    in_side = await cand.evaluate("el => !!el.closest('#side')")
                    if not in_side and await cand.is_visible():
                        target = cand
                        break
                except Exception:
                    pass
            if target is not None:
                break

        if target is None:
            return

        await target.click(timeout=3000)
        lines = caption.splitlines() or [caption]
        for idx, line in enumerate(lines):
            if line:
                await page.keyboard.insert_text(line)
            if idx < len(lines) - 1:
                await page.keyboard.press("Shift+Enter")

    async def _handle_attach(self, payload: dict) -> dict:
        pdf_path = os.path.abspath((payload.get("pdf_path") or "").strip())
        phone = (payload.get("phone") or "").strip()
        caption = (payload.get("caption") or "").strip()

        if not pdf_path or not os.path.isfile(pdf_path):
            return {"success": False, "message": "Generated PDF file disk par nahi mili."}

        try:
            page = await self._ensure_page()
        except ImportError:
            return {"success": False, "fallback": True, "message": "Playwright package installed nahi hai."}
        except Exception as e:
            return {"success": False, "fallback": True, "message": str(e)}

        if "web.whatsapp.com" not in (page.url or ""):
            await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=35000)

        login_state = await self._detect_login_state(page, max_wait=14.0)
        if login_state == "needs_qr":
            clear_session_connected()
            qr_url = await self._capture_qr_data_url(page)
            return {
                "success": False,
                "needs_qr": True,
                "qr_data_url": qr_url,
                "session_saved": False,
                "bridge_open": True,
                "message": "Pehli baar WhatsApp connect karne ke liye yeh QR code mobile se scan karein.",
            }
        if login_state == "logged_in":
            mark_session_connected()

        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) == 10:
            digits = "91" + digits

        if digits:
            chat_url = f"https://web.whatsapp.com/send?phone={digits}"
            await page.goto(chat_url, wait_until="domcontentloaded", timeout=35000)
            composer_ready = False
            deadline = time.time() + 25.0
            while time.time() < deadline:
                try:
                    dlg = page.locator("div[role='dialog'], div[data-animate-modal-popup='true']")
                    if await dlg.count() > 0:
                        txt = ((await dlg.first.inner_text(timeout=500)) or "").lower()
                        if "invalid" in txt or "not on whatsapp" in txt:
                            try:
                                await page.bring_to_front()
                            except Exception:
                                pass
                            _focus_wa_playwright_window()
                            return {
                                "success": False,
                                "invalid_phone": True,
                                "bridge_open": True,
                                "message": f"Number +{digits} WhatsApp par registered nahi hai.",
                            }
                    if await page.locator("footer div[contenteditable='true']").count() > 0:
                        composer_ready = True
                        break
                    if await page.locator("canvas[aria-label*='Scan' i], div[data-ref] canvas").count() > 0:
                        clear_session_connected()
                        qr_url = await self._capture_qr_data_url(page)
                        return {
                            "success": False,
                            "needs_qr": True,
                            "qr_data_url": qr_url,
                            "session_saved": False,
                            "bridge_open": True,
                            "message": "WhatsApp logout ho gaya hai — QR scan karke dobara connect karein.",
                        }
                except Exception:
                    pass
                await asyncio.sleep(0.35)

            if not composer_ready:
                try:
                    await page.bring_to_front()
                except Exception:
                    pass
                _focus_wa_playwright_window()
                return {
                    "success": False,
                    "message": "WhatsApp chat load hone me time lag raha hai — Retry dabayein.",
                    "bridge_open": True,
                }
        else:
            if await page.locator("footer div[contenteditable='true']").count() == 0:
                try:
                    await page.bring_to_front()
                except Exception:
                    pass
                _focus_wa_playwright_window()
                return {
                    "success": False,
                    "needs_chat_pick": True,
                    "bridge_open": True,
                    "message": "Customer mobile number save nahi hai — WhatsApp me chat select karein.",
                }

        await asyncio.sleep(0.35)
        if not await self._attach_doc_file(page, pdf_path):
            try:
                await page.bring_to_front()
            except Exception:
                pass
            _focus_wa_playwright_window()
            return {
                "success": False,
                "message": "Attach Document button nahi mila — khuli WhatsApp window check karein.",
                "bridge_open": True,
            }

        preview_ready = False
        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                if await page.locator("span[data-icon='send'], span[data-icon='wds-ic-send-filled'], button[aria-label='Send'], div[role='button'][aria-label='Send']").count() > 0:
                    preview_ready = True
                    break
            except Exception:
                pass
            await asyncio.sleep(0.25)

        if preview_ready and caption:
            await asyncio.sleep(0.25)
            await self._fill_preview_caption(page, caption)

        try:
            await page.bring_to_front()
        except Exception:
            pass
        _focus_wa_playwright_window()

        mark_session_connected()
        return {
            "success": True,
            "attached": True,
            "session_saved": True,
            "bridge_open": True,
            "message": "Chat me Invoice PDF aur Message dono attach ho gaye hain — bas Send dabayein!",
        }


_WORKER = _WhatsAppBridgeWorker()


def get_bridge_status() -> dict:
    return _WORKER.status_snapshot()


def connect_whatsapp_web_bridge() -> dict:
    return _WORKER.submit(_WORKER._handle_connect, timeout=50.0)


def check_whatsapp_web_login() -> dict:
    if not _WORKER._browser_open:
        return {"success": True, "logged_in": False, **get_bridge_status()}
    return _WORKER.submit(_WORKER._handle_check_login, timeout=12.0)


def disconnect_whatsapp_web_bridge() -> dict:
    return _WORKER.submit(_WORKER._handle_disconnect, timeout=20.0)


def attach_pdf_in_whatsapp_web(phone: str, pdf_path: str, caption: str) -> dict:
    return _WORKER.submit(
        _WORKER._handle_attach,
        {"phone": phone, "pdf_path": pdf_path, "caption": caption},
        timeout=70.0,
    )
