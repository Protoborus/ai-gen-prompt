import hashlib
import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

import eel
import requests
from bs4 import BeautifulSoup


WEB_DIR = "web"
STATE_FILE = "monitor_state.json"
CHECK_INTERVAL_SECONDS = 900
REQUEST_TIMEOUT_SECONDS = 30


eel.init(WEB_DIR)


_state_lock = threading.Lock()
_stop_event = threading.Event()
_monitor_thread: Optional[threading.Thread] = None


def _now_local_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _load_state() -> Dict[str, Any]:
    if not os.path.exists(STATE_FILE):
        return {}

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _save_state(state: Dict[str, Any]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _normalize_extracted_text(text: str) -> str:
    lines: list[str] = []
    for raw_line in text.replace("\r", "").split("\n"):
        line = " ".join(raw_line.split()).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _extract_schedule_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    tables = soup.find_all("table")
    rows: list[str] = []

    for table in tables:
        for tr in table.find_all("tr"):
            cells = [
                cell.get_text(" ", strip=True)
                for cell in tr.find_all(["th", "td"])
            ]
            if cells:
                rows.append("\t".join(cells))

    if rows:
        return "\n".join(rows)

    return soup.get_text(" ", strip=True)


def _compute_hash(text: str) -> str:
    normalized = _normalize_extracted_text(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass
class CheckResult:
    status: str
    message: str
    checked_at: str
    changed_at: Optional[str] = None

    def to_payload(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "checked_at": self.checked_at,
            "changed_at": self.changed_at,
        }


def _fetch_html(url: str) -> str:
    resp = requests.get(
        url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"User-Agent": "schedule-monitor/1.0"},
    )
    resp.raise_for_status()

    if not resp.encoding:
        resp.encoding = resp.apparent_encoding

    return resp.text


def _check_once(url: str) -> CheckResult:
    checked_at = _now_local_iso()

    html = _fetch_html(url)
    extracted = _extract_schedule_text(html)

    if not extracted.strip():
        return CheckResult(
            status="error",
            message="Не удалось извлечь текст из страницы (пустой результат).",
            checked_at=checked_at,
        )

    new_hash = _compute_hash(extracted)

    state = _load_state()
    prev_url = state.get("url")
    prev_hash = state.get("last_hash")

    if prev_url != url or not prev_hash:
        state.update({"url": url, "last_hash": new_hash, "last_checked": checked_at})
        _save_state(state)
        return CheckResult(
            status="initialized",
            message="Состояние сохранено. Следующая проверка сравнит изменения.",
            checked_at=checked_at,
        )

    if prev_hash != new_hash:
        changed_at = checked_at
        state.update(
            {
                "url": url,
                "last_hash": new_hash,
                "last_checked": checked_at,
                "last_change": changed_at,
            }
        )
        _save_state(state)
        return CheckResult(
            status="changed",
            message=f"⚠️ РАСПИСАНИЕ ИЗМЕНИЛОСЬ! ({changed_at})",
            checked_at=checked_at,
            changed_at=changed_at,
        )

    state.update({"url": url, "last_checked": checked_at})
    _save_state(state)
    return CheckResult(
        status="unchanged",
        message="Изменений не найдено.",
        checked_at=checked_at,
        changed_at=state.get("last_change"),
    )


def _send_to_ui(payload: Dict[str, Any]) -> None:
    try:
        eel.js_on_status_update(payload)
    except Exception:
        pass


def _monitor_loop(url: str) -> None:
    while not _stop_event.is_set():
        _send_to_ui({"status": "checking", "message": "Проверка...", "checked_at": _now_local_iso()})

        try:
            result = _check_once(url)
            _send_to_ui(result.to_payload())
        except Exception as e:
            _send_to_ui(
                {
                    "status": "error",
                    "message": f"Ошибка проверки: {e}",
                    "checked_at": _now_local_iso(),
                }
            )

        if _stop_event.wait(CHECK_INTERVAL_SECONDS):
            break


@eel.expose
def py_get_state() -> Dict[str, Any]:
    return _load_state()


@eel.expose
def py_start_monitoring(url: str) -> Dict[str, Any]:
    global _monitor_thread

    url = (url or "").strip()
    if not url:
        return {"ok": False, "error": "URL не указан"}

    with _state_lock:
        if _monitor_thread and _monitor_thread.is_alive():
            return {"ok": False, "error": "Мониторинг уже запущен"}

        _stop_event.clear()
        _monitor_thread = threading.Thread(target=_monitor_loop, args=(url,), daemon=True)
        _monitor_thread.start()

    return {"ok": True}


@eel.expose
def py_stop_monitoring() -> Dict[str, Any]:
    global _monitor_thread

    with _state_lock:
        if not _monitor_thread or not _monitor_thread.is_alive():
            return {"ok": True}
        _stop_event.set()
        thread = _monitor_thread

    thread.join(timeout=5)
    return {"ok": True}


if __name__ == "__main__":
    eel.start("index.html", size=(760, 520))
