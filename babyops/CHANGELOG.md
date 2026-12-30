# Changelog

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
