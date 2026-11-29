"""빌드 검증용 자체 점검 — `MousePointerFX.exe --selftest [결과파일]`.

실행 파일로 묶은 뒤 필요한 모듈 · Qt 플랫폼 플러그인 · pynput 백엔드 · Win32 호출이
빠짐없이 들어 있는지 확인한다. 창을 화면에 띄우지 않고, 시스템 커서 · 레지스트리 ·
설정 파일을 바꾸지 않는다(전역 입력 후킹만 잠깐 켰다 끈다). 중복 실행 방지(뮤텍스)를
거치지 않으므로 앱이 실행 중이어도 점검할 수 있다.

결과는 결과파일(UTF-8)에 줄 단위로 남기고, 모두 통과하면 0, 하나라도 실패하면 1.
"""
from __future__ import annotations

import ctypes
import sys
import time
import traceback
from ctypes import wintypes

_app = None  # QApplication 참조 유지(수거 방지)


def _ensure_app():
    global _app
    from PyQt6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication(sys.argv[:1])
    return _app


def _check_imports():
    from . import (app, config, cursor_renderer, effects, input_hook,  # noqa: F401
                   keycast, overlay, settings_window, win_cursor, win_ime)
    return "실행 파일" if getattr(sys, "frozen", False) else "소스"


def _check_qt():
    from PyQt6.QtGui import QGuiApplication
    _ensure_app()
    return f"플랫폼={QGuiApplication.platformName()}"


def _check_drawing():
    from PyQt6.QtCore import QRect, Qt
    from PyQt6.QtGui import QPainter, QPixmap

    from . import config
    from . import cursor_renderer as render
    from .effects import Ripple

    _ensure_app()
    pm = QPixmap(320, 200)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    try:
        cfg = config.default_config()
        for style in config.POINTER_STYLES:
            cfg["pointer"]["style"] = style
            render.draw_pointer(p, 100, 100, cfg["pointer"])
        for style in config.CLICK_STYLES:
            render.draw_click(p, Ripple(100, 100, "#3DA5FF", 60, 0.45, 4,
                                        start=0.0, style=style), 0.2)
        render.draw_trail(p, [(10, 10, 1.0), (20, 20, 0.5)], "#FF2D2D", 18, True)
        render.draw_keycast(p, "한글 Ctrl + C", QRect(0, 0, 320, 200), 20)
    finally:
        p.end()
    return f"포인터 {len(config.POINTER_STYLES)}종 · 클릭 {len(config.CLICK_STYLES)}종 · 레이저 · 키 입력"


def _check_hangul():
    from .keycast import KeyCast
    shown = []
    for keys, want in (("gks", "한"), ("Dks", "안"), ("goTDj", "했어")):
        kc = KeyCast(duration=60.0, hangul=True)
        for ch in keys:
            kc.feed_char(ch)
        if kc.text() != want:
            raise AssertionError(f"{keys!r} → {kc.text()!r} (기대 {want!r})")
        shown.append(kc.text())
    return " · ".join(shown)


def _check_overlay():
    from . import config
    from .overlay import Overlay
    _ensure_app()
    ov = Overlay(config.default_config())   # 화면에 띄우지 않음
    try:
        g = ov.geometry()
        return f"가상 화면 {g.width()}x{g.height()}"
    finally:
        ov._timer.stop()
        ov.deleteLater()


def _check_settings():
    from . import config
    from .settings_window import SettingsWindow
    _ensure_app()
    sw = SettingsWindow(config.default_config(), lambda _c: None)   # 띄우지 않음
    sw.deleteLater()
    return "탭 구성 완료"


def _check_tray_icon():
    from PyQt6.QtWidgets import QSystemTrayIcon

    from .app import _make_icon
    _ensure_app()
    if _make_icon().isNull():
        raise AssertionError("트레이 아이콘 이미지가 비어 있음")
    return f"시스템 트레이 사용 가능={QSystemTrayIcon.isSystemTrayAvailable()}"


def _check_input_hook():
    from .input_hook import InputBridge, InputHook
    _ensure_app()
    hook = InputHook(InputBridge(), "<ctrl>+<alt>+l", "<ctrl>+<alt>+k")
    hook.start()
    try:
        deadline = time.monotonic() + 3.0
        for lst in (hook._listener, hook._mouse):
            while (not getattr(lst, "_ready", False) and lst.is_alive()
                   and time.monotonic() < deadline):
                time.sleep(0.02)
            if not getattr(lst, "_ready", False):
                raise AssertionError("pynput 리스너가 준비되지 않음")
        return "키보드 · 마우스 리스너 시작/종료"
    finally:
        hook.stop()


def _check_win32():
    import win32api

    from . import win_cursor, win_ime
    win32api.GetCursorPos()
    handle = win_cursor._make_blank_cursor()
    if not handle:
        raise AssertionError("빈 커서를 만들지 못함")
    user32 = ctypes.WinDLL("user32")
    user32.DestroyCursor.argtypes = [wintypes.HANDLE]
    user32.DestroyCursor.restype = wintypes.BOOL
    user32.DestroyCursor(handle)
    return f"커서 위치 · 빈 커서 생성 · 한/영 상태={win_ime.foreground_hangul_state()}"


_STEPS = (
    ("모듈 가져오기", "_check_imports"),
    ("Qt 애플리케이션", "_check_qt"),
    ("그리기", "_check_drawing"),
    ("한글 조합", "_check_hangul"),
    ("오버레이 창", "_check_overlay"),
    ("설정 창", "_check_settings"),
    ("트레이 아이콘", "_check_tray_icon"),
    ("전역 입력 후킹(pynput)", "_check_input_hook"),
    ("Win32 호출", "_check_win32"),
)


def run_selftest(out_path: str | None = None) -> int:
    started = time.monotonic()
    kind = "실행 파일" if getattr(sys, "frozen", False) else "소스"
    lines = [f"Mouse Pointer FX 자체 점검 ({kind})"]
    ok = True
    for name, fn_name in _STEPS:
        fn = globals()[fn_name]   # 테스트에서 교체할 수 있게 실행 시점에 찾음
        try:
            detail = fn()
            lines.append(f"OK   {name}" + (f" — {detail}" if detail else ""))
        except Exception:
            ok = False
            lines.append(f"FAIL {name}")
            lines.append(traceback.format_exc().rstrip())
    lines.append(f"결과: {'통과' if ok else '실패'} ({time.monotonic() - started:.2f}초)")
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
    try:
        print(text)   # 창 모드 exe 에서는 stdout 이 없어 조용히 넘어간다
    except Exception:
        pass
    return 0 if ok else 1
