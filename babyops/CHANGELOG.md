# Changelog

## [1.3.5] - 2027-01-01

### Added
- **Rolling 30-Day Active Window & Permanent Server Archive:** Non-health events older than 30 days are automatically archived to `/data/babyops_archive.json` (atomically before pruning from active state) instead of being wiped on the 1st of each month. Added `GET /api/archive` and `GET /api/archive/export` (JSON & CSV), an in-app **Archive** browser under Timeline, and Full Archive export buttons in Settings.
- **Data Analytics View:** Added a **Log | Analytics | Archive** segmented toggle inside Timeline plus a quick `📊` shortcut in the header, featuring `Today`, `7 Days`, `30 Days`, and `All Time` (active + archive) timeframes, KPI cards (e.g. `"X diapers this week"`, feeds, bottle mL, sleep hours, pumping mL, health/activity counts), and a pure-SVG daily trend bar chart.

### Changed
- **Home Diaper Card Shows Selected Default Size Only:** Updated the Home Diapers counter card and `LOW` alert badge to display and track only the currently selected default diaper size (while keeping per-size totals on the Supplies tab).
- **Breastfeed Default Duration:** Defaulted manual Breastfeed logs to `0` minutes for both Left and Right (while Feed timer logs pre-fill the actual timer minutes).
- **Version Bump:** Updated `config.yaml`, `<title>`, `defaultState().version`, and the Settings modal label to `1.3.5`.

### Fixed
- **Two-Phone / Mobile Multi-Device Sync Loss:** Replaced blind full-state overwrites on `POST /api/state` with server-side per-ID merging for events, growth, supplies, schedules, timers, and inventory (with deletion tombstones and `updatedAt` resolution). Added a serialized client save queue with retry, stale-poll rejection via sync generation counters, `Cache-Control: no-store` on API responses, and instant mobile wake-up sync on `visibilitychange`, `focus`, and `online`.
- **Diaper Log Undo & Stock Restore:** Fixed the 5-second Undo toast after logging a diaper to restore the selected default size count in `diaperSizes` accurately and reflect the default size count in the toast message.
- **Mobile & Home Assistant Companion App Downloads:** Fixed archive, JSON backup, Supplies, and Pediatrician CSV downloads on mobile Safari and HA Companion WebViews by fetching via the active Ingress session, delaying Blob URL revocation, and providing a mobile Share (`Save to Files`) / Download / Copy / Open-in-Browser export sheet with offline fallback.

## [1.3.4] - 2026-12-30

### Added
- **Home Assistant Alarm Events:** Fire `babyops_alarm` events on state transitions for `feed_overdue`, `medicine_due`, and `fever_alarm`.
- **Legacy State Migration:** Automatically migrate `/data/baby_os_state.json` to `/data/babyops_state.json` on startup when the new state file does not yet exist.

### Changed
- **Version Bump:** Updated `config.yaml`, `<title>`, `defaultState().version`, and the Settings modal label to `1.3.4`.
- **Dark Mode Default & Flash Prevention:** Defaulted theme state to dark mode and injected an early inline theme loader before styles render to prevent light-mode flash on load.
- **Feed Countdown Single Source of Truth:** Anchored the Next Feed Countdown (Home card, Nursery Mode, Timeline reminders, and Home Assistant sensors) to `timers.feed.feedStartedAt` when newer than the latest logged feed start time, and removed the stale `countdownRemainingMs` decrement loop from `tickTimers()`.
- **Feed Start Date & Time Modal:** Labeled the timestamp field `Feed Start Date & Time` for Breastfeed and Bottle feed modals, and pre-filled Breastfeed modals opened from the Feed tile `Log` button with `feedStartedAt` (keeping `feedStartedAt` anchored if the modal is cancelled).

### Fixed
- **Live Feed Timer Switching:** Preserved `feedStartedAt` when switching sides (`L` <-> `R` or Nursery Mode `Switch`) and flushed active-side elapsed time cleanly.
- **Backdated Log Protection:** Prevented backdated historical Bottle/Breastfeed logs from overwriting a newer active `feedStartedAt` anchor.
- **Multi-Device Home Assistant Sync:** Guarded `pullStateFromHA()` against overwriting state while a modal is open or a timer is running, and included `feedStartedAt`, timer `running` states, and latest event timestamps in the polling signature.
- **Backend Summary Parity & Atomic Writes:** Updated `compute_summary()` in `server.py` to prefer newer `timers.feed.feedStartedAt` over `last_feed.time`, and made `save_state()` write atomically via temp file + `flush` + `os.fsync` + `os.replace`.
