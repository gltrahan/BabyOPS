import json
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("babyops_PORT", "8099"))
DATA_FILE = os.environ.get("babyops_DATA_FILE", "/data/babyops_state.json")
LEGACY_DATA_FILE = os.environ.get("babyops_LEGACY_DATA_FILE", "/data/baby_os_state.json")
OPTIONS_FILE = os.environ.get("babyops_OPTIONS_FILE", "/data/options.json")
HA_TOKEN = os.environ.get("HA_SUPERVISOR_TOKEN", "")
HA_API_URL = os.environ.get("HA_API_URL", "http://supervisor/core/api")
INDEX_PATH = os.path.join(os.path.dirname(__file__), "index.html")

state_lock = threading.Lock()
_alarm_state = {"feed_overdue": False, "medicine_due": False, "fever_alarm": False}


def load_options():
    defaults = {"push_to_ha": True, "fever_threshold_c": 38.0, "sync_interval_sec": 30}
    try:
        with open(OPTIONS_FILE, "r", encoding="utf-8") as f:
            defaults.update(json.load(f))
    except Exception:
        pass
    return defaults


def load_state():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        if LEGACY_DATA_FILE and os.path.exists(LEGACY_DATA_FILE):
            try:
                with open(LEGACY_DATA_FILE, "r", encoding="utf-8") as f:
                    legacy = json.load(f)
                save_state(legacy)
                return legacy
            except Exception:
                return None
        return None
    except Exception:
        return None


def save_state(data):
    data_dir = os.path.dirname(os.path.abspath(DATA_FILE))
    os.makedirs(data_dir, exist_ok=True)
    tmp_path = f"{DATA_FILE}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, DATA_FILE)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def parse_iso_ms(val):
    if not val:
        return 0
    if isinstance(val, (int, float)):
        return int(val) if val > 0 else 0
    try:
        s = str(val).strip()
        if not s:
            return 0
        try:
            num = float(s)
            return int(num) if num > 0 else 0
        except ValueError:
            pass
        s = s.replace("Z", "+00:00")
        return int(datetime.fromisoformat(s).timestamp() * 1000)
    except Exception:
        return 0


def compute_summary(state):
    now_ms = int(time.time() * 1000)
    opts = load_options()
    fever_thresh = float(opts.get("fever_threshold_c", 38.0))
    if not state:
        return {"ready": False}

    active_child = None
    children = state.get("children")
    if isinstance(children, list) and children:
        active_id = state.get("activeChildId")
        active_child = next((c for c in children if isinstance(c, dict) and c.get("id") == active_id), children[0])
        if not isinstance(active_child, dict):
            active_child = None

    raw_events = state.get("events")
    if raw_events is None and active_child:
        raw_events = active_child.get("events", [])
    events = sorted(raw_events or [], key=lambda e: parse_iso_ms(e.get("time")), reverse=True)

    raw_interval = state.get("feedIntervalMin")
    if raw_interval is None and active_child:
        raw_interval = active_child.get("feedIntervalMin", 180)
    interval_min = int(raw_interval or 180)

    timers = state.get("timers")
    if timers is None and active_child:
        timers = active_child.get("timers", {})
    timers = timers or {}

    last_feed = next(
        (
            e
            for e in events
            if e.get("type") in ("breastfeed", "bottle")
            or (e.get("type") == "pump" and e.get("storage") == "Fed immediately")
        ),
        None,
    )
    last_feed_ms = parse_iso_ms(last_feed.get("time")) if last_feed else 0

    feed_timer = timers.get("feed") if isinstance(timers.get("feed"), dict) else {}
    feed_started_ms = parse_iso_ms(feed_timer.get("feedStartedAt"))

    anchor_feed_ms = 0
    last_feed_time = last_feed.get("time") if last_feed else None
    if feed_started_ms > 0 and feed_started_ms >= last_feed_ms:
        anchor_feed_ms = feed_started_ms
        if feed_started_ms > last_feed_ms:
            last_feed_time = datetime.fromtimestamp(feed_started_ms / 1000, tz=timezone.utc).isoformat()
    elif last_feed_ms > 0:
        anchor_feed_ms = last_feed_ms

    next_feed_in_min = None
    feed_overdue = False
    if anchor_feed_ms > 0:
        due_ms = anchor_feed_ms + interval_min * 60000
        next_feed_in_min = round((due_ms - now_ms) / 60000)
        feed_overdue = next_feed_in_min <= 0

    last_diaper = next((e for e in events if e.get("type") == "diaper"), None)
    last_sleep = next((e for e in events if e.get("type") == "sleep"), None)
    last_bath = next((e for e in events if e.get("type") == "bath"), None)
    latest_temp = next((e for e in events if e.get("type") == "temperature"), None)

    temp_c = float(latest_temp["tempC"]) if latest_temp and latest_temp.get("tempC") is not None else None
    fever_alarm = temp_c is not None and temp_c >= fever_thresh

    meds = [e for e in events if e.get("type") == "medicine" and float(e.get("recurringHours") or 0) > 0]
    latest_by_med = {}
    for m in meds:
        key = (m.get("medName") or "").strip().lower()
        if key and key not in latest_by_med:
            latest_by_med[key] = m
    next_med = None
    for m in latest_by_med.values():
        due_ms = parse_iso_ms(m.get("time")) + int(float(m.get("recurringHours")) * 3600000)
        mins = round((due_ms - now_ms) / 60000)
        if next_med is None or mins < next_med["due_in_min"]:
            next_med = {"name": m.get("medName"), "due_in_min": mins}

    sleep_active = bool((timers.get("sleep") or {}).get("running"))

    return {
        "ready": True,
        "baby_name": state.get("babyName") or (active_child.get("name") if active_child else None) or "babyOPS",
        "next_feed_in_min": next_feed_in_min,
        "feed_overdue": feed_overdue,
        "last_feed_time": last_feed_time,
        "last_diaper": last_diaper.get("diaperType") if last_diaper else None,
        "last_diaper_time": last_diaper.get("time") if last_diaper else None,
        "last_sleep_quality": last_sleep.get("quality") if last_sleep else None,
        "last_sleep_time": last_sleep.get("time") if last_sleep else None,
        "last_bath_time": last_bath.get("time") if last_bath else None,
        "latest_temp_c": temp_c,
        "latest_temp_loc": latest_temp.get("tempLoc") if latest_temp else None,
        "fever_alarm": fever_alarm,
        "sleep_active": sleep_active,
        "next_med": next_med,
    }


def ha_set_state(entity_id, value, attributes=None):
    if not HA_TOKEN:
        return
    opts = load_options()
    if not opts.get("push_to_ha", True):
        return
    url = f"{HA_API_URL}/states/{entity_id}"
    payload = json.dumps({"state": value, "attributes": attributes or {}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {HA_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception:
        pass


def ha_fire_event(event_type, event_data):
    if not HA_TOKEN:
        return
    url = f"{HA_API_URL}/events/{event_type}"
    payload = json.dumps(event_data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception:
        pass


def push_all_to_ha(state):
    summary = compute_summary(state)
    if not summary.get("ready"):
        return

    ha_set_state(
        "sensor.babyops_next_feed_in_min",
        summary["next_feed_in_min"] if summary["next_feed_in_min"] is not None else "unknown",
        {
            "friendly_name": "babyOPS Next Feed Countdown",
            "unit_of_measurement": "min",
            "icon": "mdi:baby-bottle-outline",
            "last_feed_time": summary["last_feed_time"],
        },
    )
    ha_set_state(
        "binary_sensor.babyops_feed_overdue",
        "on" if summary["feed_overdue"] else "off",
        {"friendly_name": "babyOPS Feed Overdue", "icon": "mdi:clock-alert-outline"},
    )
    ha_set_state(
        "sensor.babyops_last_diaper",
        summary["last_diaper"] or "unknown",
        {
            "friendly_name": "babyOPS Last Diaper",
            "icon": "mdi:human-baby-changing-table",
            "last_time": summary["last_diaper_time"],
        },
    )
    ha_set_state(
        "sensor.babyops_last_sleep",
        summary["last_sleep_quality"] or "unknown",
        {
            "friendly_name": "babyOPS Last Sleep",
            "icon": "mdi:sleep",
            "last_time": summary["last_sleep_time"],
        },
    )
    ha_set_state(
        "binary_sensor.babyops_sleep_active",
        "on" if summary["sleep_active"] else "off",
        {"friendly_name": "babyOPS Sleep Timer Active", "device_class": "running", "icon": "mdi:crib"},
    )
    ha_set_state(
        "sensor.babyops_latest_temperature",
        summary["latest_temp_c"] if summary["latest_temp_c"] is not None else "unknown",
        {
            "friendly_name": "babyOPS Latest Temperature",
            "unit_of_measurement": "°C",
            "device_class": "temperature",
            "location": summary["latest_temp_loc"],
        },
    )
    ha_set_state(
        "binary_sensor.babyops_fever_alarm",
        "on" if summary["fever_alarm"] else "off",
        {"friendly_name": "babyOPS Fever Alarm", "device_class": "problem", "icon": "mdi:thermometer-alert"},
    )

    nm = summary["next_med"]
    medicine_due = bool(nm and nm["due_in_min"] <= 0)
    ha_set_state(
        "sensor.babyops_next_medicine",
        nm["due_in_min"] if nm else "unknown",
        {
            "friendly_name": "babyOPS Next Medicine",
            "unit_of_measurement": "min",
            "medicine_name": nm["name"] if nm else None,
            "icon": "mdi:pill",
        },
    )

    current_alarms = {
        "feed_overdue": bool(summary["feed_overdue"]),
        "medicine_due": medicine_due,
        "fever_alarm": bool(summary["fever_alarm"]),
    }
    for alarm_type, active in current_alarms.items():
        if active and not _alarm_state[alarm_type]:
            payload = {
                "alarm_type": alarm_type,
                "baby_name": summary["baby_name"],
            }
            if alarm_type == "feed_overdue":
                payload["next_feed_in_min"] = summary["next_feed_in_min"]
            elif alarm_type == "medicine_due" and nm:
                payload["medicine_name"] = nm["name"]
                payload["due_in_min"] = nm["due_in_min"]
            elif alarm_type == "fever_alarm":
                payload["temp_c"] = summary["latest_temp_c"]
                payload["location"] = summary["latest_temp_loc"]
            ha_fire_event("babyops_alarm", payload)
        _alarm_state[alarm_type] = active


def periodic_sync():
    while True:
        opts = load_options()
        interval = max(10, int(opts.get("sync_interval_sec", 30)))
        with state_lock:
            st = load_state()
            if st:
                push_all_to_ha(st)
        time.sleep(interval)


class BabyOSHandler(BaseHTTPRequestHandler):
    def _send_json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            with open(INDEX_PATH, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/state":
            with state_lock:
                st = load_state()
            self._send_json(200, st or {})
        elif path == "/api/summary":
            with state_lock:
                st = load_state()
            self._send_json(200, compute_summary(st))
        else:
            self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Invalid JSON"})
            return

        if path == "/api/state":
            with state_lock:
                save_state(payload)
            push_all_to_ha(payload)
            self._send_json(200, {"ok": True})
        elif path == "/api/event":
            with state_lock:
                st = load_state() or {"events": []}
                payload.setdefault("id", f"ha_{int(time.time() * 1000)}")
                payload.setdefault("time", datetime.now(timezone.utc).isoformat())
                st.setdefault("events", []).append(payload)
                save_state(st)
            push_all_to_ha(st)
            ha_fire_event("babyops_event", payload)
            self._send_json(200, {"ok": True, "event": payload})
        else:
            self._send_json(404, {"error": "Not found"})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    t = threading.Thread(target=periodic_sync, daemon=True)
    t.start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), BabyOSHandler)
    print(f"babyOPS listening on 0.0.0.0:{PORT}")
    server.serve_forever()