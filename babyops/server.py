import csv
import io
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("BABYOPS_PORT") or os.environ.get("babyops_PORT") or "8099")
DATA_FILE = (
    os.environ.get("BABYOPS_DATA_FILE")
    or os.environ.get("babyops_DATA_FILE")
    or "/data/babyops_state.json"
)
LEGACY_DATA_FILE = (
    os.environ.get("BABYOPS_LEGACY_DATA_FILE")
    or os.environ.get("babyops_LEGACY_DATA_FILE")
    or "/data/baby_os_state.json"
)
OPTIONS_FILE = (
    os.environ.get("BABYOPS_OPTIONS_FILE")
    or os.environ.get("babyops_OPTIONS_FILE")
    or "/data/options.json"
)


def _default_archive_file(data_file):
    if data_file == "/data/babyops_state.json":
        return "/data/babyops_archive.json"
    base, ext = os.path.splitext(data_file)
    return f"{base}_archive{ext or '.json'}"


ARCHIVE_FILE = (
    os.environ.get("BABYOPS_ARCHIVE_FILE")
    or os.environ.get("babyops_ARCHIVE_FILE")
    or _default_archive_file(DATA_FILE)
)
HA_TOKEN = os.environ.get("HA_SUPERVISOR_TOKEN", "")
HA_API_URL = os.environ.get("HA_API_URL", "http://supervisor/core/api")
INDEX_PATH = os.path.join(os.path.dirname(__file__), "index.html")

ROLLING_WINDOW_MS = 30 * 24 * 60 * 60 * 1000
TOMBSTONE_TTL_MS = 90 * 24 * 60 * 60 * 1000
HEALTH_EVENT_TYPES = {"medicine", "temperature", "milestone", "vaccine"}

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


def _atomic_write_json(path, data):
    data_dir = os.path.dirname(os.path.abspath(path))
    os.makedirs(data_dir, exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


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
    _atomic_write_json(DATA_FILE, data)


def load_archive():
    try:
        with open(ARCHIVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("children"), dict):
                return data
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return {"version": 1, "children": {}}


def save_archive(data):
    _atomic_write_json(ARCHIVE_FILE, data)


def _clean_tombstones(a, b, now_ms):
    merged = {}
    cutoff = now_ms - TOMBSTONE_TTL_MS
    for src in (a, b):
        if isinstance(src, dict):
            for k, ts in src.items():
                try:
                    t = int(ts or 0)
                except Exception:
                    t = now_ms
                if t >= cutoff and (k not in merged or t > merged[k]):
                    merged[str(k)] = t
    return merged


def _merge_items_by_id(existing_list, incoming_list, tombstones):
    by_id = {}
    order = []

    def _put(item, prefer_incoming=False):
        if not isinstance(item, dict):
            return
        item_id = item.get("id")
        if not item_id:
            return
        item_id = str(item_id)
        item_updated = int(item.get("updatedAt") or 0)
        deleted_at = tombstones.get(item_id)
        if deleted_at is not None and item_updated <= deleted_at:
            return
        if item_id not in by_id:
            by_id[item_id] = item
            order.append(item_id)
        else:
            prev = by_id[item_id]
            prev_updated = int(prev.get("updatedAt") or 0)
            if item_updated > prev_updated or (prefer_incoming and item_updated == prev_updated):
                by_id[item_id] = item

    for it in (existing_list or []):
        _put(it, prefer_incoming=False)
    for it in (incoming_list or []):
        _put(it, prefer_incoming=True)
    return [by_id[i] for i in order if i in by_id]


def _merge_child(ex_c, in_c, now_ms):
    merged = dict(in_c)

    del_events = _clean_tombstones(ex_c.get("deletedEventIds"), in_c.get("deletedEventIds"), now_ms)
    merged["deletedEventIds"] = del_events
    merged["events"] = _merge_items_by_id(ex_c.get("events"), in_c.get("events"), del_events)

    del_growth = _clean_tombstones(ex_c.get("deletedGrowthIds"), in_c.get("deletedGrowthIds"), now_ms)
    merged["deletedGrowthIds"] = del_growth
    merged["growth"] = _merge_items_by_id(ex_c.get("growth"), in_c.get("growth"), del_growth)

    del_supplies = _clean_tombstones(ex_c.get("deletedSupplyIds"), in_c.get("deletedSupplyIds"), now_ms)
    merged["deletedSupplyIds"] = del_supplies
    merged["otherSupplies"] = _merge_items_by_id(ex_c.get("otherSupplies"), in_c.get("otherSupplies"), del_supplies)

    # Preserve non-destructive schedule records across devices
    ex_done = ex_c.get("scheduleDone") if isinstance(ex_c.get("scheduleDone"), dict) else {}
    in_done = in_c.get("scheduleDone") if isinstance(in_c.get("scheduleDone"), dict) else {}
    del_sched = _clean_tombstones(ex_c.get("deletedScheduleIds"), in_c.get("deletedScheduleIds"), now_ms)
    merged["deletedScheduleIds"] = del_sched
    merged_done = {**ex_done, **in_done}
    for sid in list(merged_done.keys()):
        if sid in del_sched and not in_done.get(sid):
            merged_done.pop(sid, None)
    merged["scheduleDone"] = merged_done

    ex_det = ex_c.get("scheduleDetails") if isinstance(ex_c.get("scheduleDetails"), dict) else {}
    in_det = in_c.get("scheduleDetails") if isinstance(in_c.get("scheduleDetails"), dict) else {}
    merged["scheduleDetails"] = {**ex_det, **in_det}

    # Preserve newer timer updates per timer key so logging on a stale phone doesn't kill a live timer
    ex_timers = ex_c.get("timers") if isinstance(ex_c.get("timers"), dict) else {}
    in_timers = in_c.get("timers") if isinstance(in_c.get("timers"), dict) else {}
    merged_timers = dict(in_timers)
    for tkey in ("feed", "pump", "sleep", "tummy"):
        et = ex_timers.get(tkey) if isinstance(ex_timers.get(tkey), dict) else None
        it = in_timers.get(tkey) if isinstance(in_timers.get(tkey), dict) else None
        if et and it:
            et_ts = int(et.get("updatedAt") or 0)
            it_ts = int(it.get("updatedAt") or 0)
            if et_ts > it_ts:
                merged_timers[tkey] = et
            else:
                merged_timers[tkey] = it
        elif et and not it:
            merged_timers[tkey] = et
    merged["timers"] = merged_timers

    # Preserve newer inventory updates so stale phones don't revert restocks
    if int(ex_c.get("diaperStockUpdatedAt") or 0) > int(in_c.get("diaperStockUpdatedAt") or 0):
        merged["diaperStock"] = ex_c.get("diaperStock", merged.get("diaperStock"))
        merged["diaperSizes"] = ex_c.get("diaperSizes", merged.get("diaperSizes"))
        merged["diaperStockUpdatedAt"] = ex_c.get("diaperStockUpdatedAt")

    if int(ex_c.get("milkStockUpdatedAt") or 0) > int(in_c.get("milkStockUpdatedAt") or 0):
        merged["milkStock"] = ex_c.get("milkStock", merged.get("milkStock"))
        merged["milkStockUpdatedAt"] = ex_c.get("milkStockUpdatedAt")

    return merged


def _sync_active_child_mirrors(state):
    children = state.get("children")
    if isinstance(children, list) and children:
        active_id = state.get("activeChildId")
        active = next((c for c in children if isinstance(c, dict) and c.get("id") == active_id), children[0])
        if isinstance(active, dict):
            state["activeChildId"] = active.get("id")
            state["babyName"] = active.get("name", state.get("babyName", "babyOPS"))
            state["feedIntervalMin"] = active.get("feedIntervalMin", state.get("feedIntervalMin", 180))
            state["events"] = active.get("events", [])
            state["timers"] = active.get("timers", {})
    return state


def merge_states(existing, incoming):
    now_ms = int(time.time() * 1000)
    if not isinstance(incoming, dict):
        return existing or {}

    replace_all = bool(incoming.get("_replaceAll"))
    cleaned_incoming = {k: v for k, v in incoming.items() if k != "_replaceAll"}

    prev_rev = int(existing.get("serverRev") or 0) if isinstance(existing, dict) else 0
    in_rev = int(cleaned_incoming.get("serverRev") or 0)
    next_rev = max(prev_rev, in_rev) + 1

    if replace_all or not isinstance(existing, dict) or not existing:
        cleaned_incoming["serverRev"] = next_rev
        return _sync_active_child_mirrors(cleaned_incoming)

    ex_children = existing.get("children")
    in_children = cleaned_incoming.get("children")

    if isinstance(ex_children, list) and isinstance(in_children, list):
        merged = dict(existing)
        merged.update(cleaned_incoming)
        del_children = _clean_tombstones(
            existing.get("deletedChildIds"), cleaned_incoming.get("deletedChildIds"), now_ms
        )
        merged["deletedChildIds"] = del_children

        ex_map = {str(c.get("id")): c for c in ex_children if isinstance(c, dict) and c.get("id")}
        in_map = {str(c.get("id")): c for c in in_children if isinstance(c, dict) and c.get("id")}

        merged_children = []
        seen = set()
        for c in in_children:
            if not isinstance(c, dict) or not c.get("id"):
                continue
            cid = str(c["id"])
            if cid in del_children:
                continue
            seen.add(cid)
            if cid in ex_map:
                merged_children.append(_merge_child(ex_map[cid], c, now_ms))
            else:
                merged_children.append(dict(c))

        for c in ex_children:
            if not isinstance(c, dict) or not c.get("id"):
                continue
            cid = str(c["id"])
            if cid in seen or cid in del_children:
                continue
            merged_children.append(dict(c))

        if merged_children:
            merged["children"] = merged_children
        merged["serverRev"] = next_rev
        return _sync_active_child_mirrors(merged)

    # Flat/legacy payload without multi-child array
    merged = dict(existing)
    merged.update(cleaned_incoming)
    if isinstance(existing.get("events"), list) and isinstance(cleaned_incoming.get("events"), list):
        del_ev = _clean_tombstones(
            existing.get("deletedEventIds"), cleaned_incoming.get("deletedEventIds"), now_ms
        )
        merged["deletedEventIds"] = del_ev
        merged["events"] = _merge_items_by_id(existing.get("events"), cleaned_incoming.get("events"), del_ev)
    merged["serverRev"] = next_rev
    return merged


def archive_old_events(state, now_ms=None):
    """Move non-health events older than 30 days into ARCHIVE_FILE atomically before removing from active state."""
    if not isinstance(state, dict):
        return 0
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    cutoff_ms = now_ms - ROLLING_WINDOW_MS

    to_archive_by_child = {}
    keep_by_child = {}

    children = state.get("children")
    if isinstance(children, list) and children:
        for child in children:
            if not isinstance(child, dict):
                continue
            cid = str(child.get("id") or "default")
            events = child.get("events") or []
            keep = []
            old = []
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                if ev.get("type") in HEALTH_EVENT_TYPES:
                    keep.append(ev)
                    continue
                ev_ms = parse_iso_ms(ev.get("time"))
                if 0 < ev_ms < cutoff_ms:
                    old.append(ev)
                else:
                    keep.append(ev)
            if old:
                to_archive_by_child[cid] = old
                keep_by_child[cid] = keep
    elif isinstance(state.get("events"), list):
        cid = str(state.get("activeChildId") or "default")
        keep = []
        old = []
        for ev in state["events"]:
            if not isinstance(ev, dict):
                continue
            if ev.get("type") in HEALTH_EVENT_TYPES:
                keep.append(ev)
                continue
            ev_ms = parse_iso_ms(ev.get("time"))
            if 0 < ev_ms < cutoff_ms:
                old.append(ev)
            else:
                keep.append(ev)
        if old:
            to_archive_by_child[cid] = old
            keep_by_child[cid] = keep

    if not to_archive_by_child:
        return 0

    archive = load_archive()
    arch_children = archive.setdefault("children", {})
    archived_count = 0

    for cid, old_events in to_archive_by_child.items():
        existing_arch = arch_children.get(cid) if isinstance(arch_children.get(cid), list) else []
        merged_arch = _merge_items_by_id(existing_arch, old_events, {})
        merged_arch.sort(key=lambda e: parse_iso_ms(e.get("time")), reverse=True)
        arch_children[cid] = merged_arch
        archived_count += len(old_events)

    archive["updatedAt"] = datetime.now(timezone.utc).isoformat()
    # Persist archive FIRST so events can never be lost if disk write fails
    save_archive(archive)

    if isinstance(children, list) and children:
        for child in children:
            if isinstance(child, dict):
                cid = str(child.get("id") or "default")
                if cid in keep_by_child:
                    child["events"] = keep_by_child[cid]
        _sync_active_child_mirrors(state)
    elif "default" in keep_by_child or str(state.get("activeChildId") or "default") in keep_by_child:
        cid = str(state.get("activeChildId") or "default")
        state["events"] = keep_by_child.get(cid, state.get("events", []))

    return archived_count


def build_combined_history(state, archive, child_id=None):
    """Combine archived + active events (deduplicated by id) for full history export."""
    rows = []
    child_names = {}
    active_by_child = {}

    if isinstance(state, dict):
        children = state.get("children")
        if isinstance(children, list) and children:
            for c in children:
                if isinstance(c, dict) and c.get("id"):
                    cid = str(c["id"])
                    child_names[cid] = c.get("name") or cid
                    active_by_child[cid] = c.get("events") or []
        elif isinstance(state.get("events"), list):
            cid = str(state.get("activeChildId") or "default")
            child_names[cid] = state.get("babyName") or "Baby"
            active_by_child[cid] = state.get("events") or []

    arch_children = archive.get("children", {}) if isinstance(archive, dict) else {}
    all_cids = set(active_by_child.keys()) | set(arch_children.keys())
    if child_id:
        all_cids = {str(child_id)} if str(child_id) in all_cids else set()

    for cid in sorted(all_cids):
        combined = _merge_items_by_id(arch_children.get(cid) or [], active_by_child.get(cid) or [], {})
        combined.sort(key=lambda e: parse_iso_ms(e.get("time")), reverse=True)
        cname = child_names.get(cid, cid)
        for ev in combined:
            rows.append((cid, cname, ev))
    return rows


def format_archive_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Child", "Time", "Type", "Details", "DurationMin", "VolumeMl", "TempC", "Notes"])
    for _, cname, ev in rows:
        etype = ev.get("type", "")
        details = []
        if etype == "diaper":
            details.append(ev.get("diaperType") or "wet")
            if ev.get("color"):
                details.append(str(ev["color"]))
            if ev.get("blowout"):
                details.append("blowout")
        elif etype == "bottle":
            details.append(str(ev.get("content") or "Bagged"))
        elif etype == "breastfeed":
            details.append(f"L:{ev.get('leftMin', 0)}m R:{ev.get('rightMin', 0)}m")
        elif etype == "pump":
            details.append(str(ev.get("storage") or ""))
        elif etype == "sleep":
            details.append(f"{ev.get('sleepType', '')} {ev.get('quality', '')}".strip())
        elif etype == "medicine":
            details.append(f"{ev.get('medName', '')} {ev.get('dose', '')}{ev.get('doseUnit', '')}".strip())
        elif etype == "temperature":
            details.append(str(ev.get("tempLoc") or ""))
        elif etype == "vaccine":
            details.append(str(ev.get("vaccineName") or "Custom Vaccine"))
        dur = ev.get("durationMin")
        if dur is None and etype == "breastfeed":
            dur = (ev.get("leftMin") or 0) + (ev.get("rightMin") or 0)
        writer.writerow([
            cname,
            ev.get("time", ""),
            etype,
            " / ".join([d for d in details if d]),
            dur if dur is not None else "",
            ev.get("volumeMl", ""),
            ev.get("tempC", ""),
            ev.get("notes", ""),
        ])
    return buf.getvalue()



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
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_download(self, code, content_type, filename, body_bytes):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            with open(INDEX_PATH, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif path == "/api/state":
            with state_lock:
                st = load_state()
                if st and archive_old_events(st) > 0:
                    st["serverRev"] = int(st.get("serverRev") or 0) + 1
                    save_state(st)
            self._send_json(200, st or {})
        elif path == "/api/summary":
            with state_lock:
                st = load_state()
            self._send_json(200, compute_summary(st))
        elif path == "/api/archive":
            child_id = (qs.get("child_id") or [None])[0]
            with state_lock:
                arch = load_archive()
            arch_children = arch.get("children", {})
            if child_id:
                evs = arch_children.get(str(child_id)) or []
                self._send_json(200, {
                    "ok": True,
                    "child_id": str(child_id),
                    "count": len(evs),
                    "events": evs,
                    "updatedAt": arch.get("updatedAt"),
                })
            else:
                total = sum(len(v) for v in arch_children.values() if isinstance(v, list))
                self._send_json(200, {
                    "ok": True,
                    "total_count": total,
                    "children": arch_children,
                    "updatedAt": arch.get("updatedAt"),
                })
        elif path == "/api/archive/export":
            child_id = (qs.get("child_id") or [None])[0]
            fmt = ((qs.get("format") or ["json"])[0] or "json").lower()
            with state_lock:
                st = load_state() or {}
                arch = load_archive()
            rows = build_combined_history(st, arch, child_id=child_id)
            date_tag = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            if fmt == "csv":
                csv_text = format_archive_csv(rows)
                self._send_download(
                    200,
                    "text/csv; charset=utf-8",
                    f"babyops-full-archive-{date_tag}.csv",
                    csv_text.encode("utf-8"),
                )
            else:
                grouped = {}
                for cid, cname, ev in rows:
                    entry = grouped.setdefault(cid, {"childId": cid, "childName": cname, "events": []})
                    entry["events"].append(ev)
                payload = {
                    "exportedAt": datetime.now(timezone.utc).isoformat(),
                    "totalEvents": len(rows),
                    "children": grouped,
                }
                self._send_download(
                    200,
                    "application/json; charset=utf-8",
                    f"babyops-full-archive-{date_tag}.json",
                    json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
                )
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
                existing = load_state()
                merged = merge_states(existing, payload)
                archived = archive_old_events(merged)
                save_state(merged)
            push_all_to_ha(merged)
            self._send_json(200, {
                "ok": True,
                "rev": merged.get("serverRev", 0),
                "archived": archived,
                "state": merged,
            })
        elif path == "/api/event":
            now_ms = int(time.time() * 1000)
            with state_lock:
                st = load_state() or {"events": []}
                payload.setdefault("id", f"ha_{now_ms}")
                payload.setdefault("time", datetime.now(timezone.utc).isoformat())
                payload.setdefault("updatedAt", now_ms)
                children = st.get("children")
                if isinstance(children, list) and children:
                    active_id = st.get("activeChildId")
                    active = next(
                        (c for c in children if isinstance(c, dict) and c.get("id") == active_id),
                        children[0],
                    )
                    if isinstance(active, dict):
                        active.setdefault("events", []).append(payload)
                    _sync_active_child_mirrors(st)
                else:
                    st.setdefault("events", []).append(payload)
                st["serverRev"] = int(st.get("serverRev") or 0) + 1
                archive_old_events(st)
                save_state(st)
            push_all_to_ha(st)
            ha_fire_event("babyops_event", payload)
            self._send_json(200, {"ok": True, "event": payload})
        else:
            self._send_json(404, {"error": "Not found"})

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    with state_lock:
        existing_on_boot = load_state()
        if existing_on_boot and archive_old_events(existing_on_boot) > 0:
            existing_on_boot["serverRev"] = int(existing_on_boot.get("serverRev") or 0) + 1
            save_state(existing_on_boot)
    t = threading.Thread(target=periodic_sync, daemon=True)
    t.start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), BabyOSHandler)
    print(f"babyOPS listening on 0.0.0.0:{PORT}")
    server.serve_forever()