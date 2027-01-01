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

# babyOPS v1.3.3 Changelog

## Added
- Independent low-stock alert thresholds for empty bags (`LOW BAGS`) and milk bank volume (`LOW ML`) inside the **Milk Bank** modal and Home card.
- **Other Supplies** custom inventory management (`+ Add Item`, quantity `-1`/`+1` controls, **Edit** modal, unit labels, and per-item `LOW` badges).
- Scoped **Supplies Backup** (`Export Supplies` / `Import Supplies` JSON) for the active child without modifying event logs or live timers.

## Changed
- Renamed the Home **Milk Bags** card to **Milk Bank** with matching `text-sm font-black tabular` typography for both empty bag count and stored mL.
- Renamed the Supplies tab milk section to **Supplies and Milk Bank** and its button to **Restock**.
- Added icons to inventory headers: `🧷 Diapers`, `🥛 Milk Bank`, and `🗳️ Other Supplies`.
- Renamed the **Feed Timer** tile heading to **Feed** and the Quick Log bottle button to **Bottle feed**.
- Simplified canonical milk labels to **Bagged** and **Bottled** (plus **Fed immediately** for pumping and **Formula** for bottle feeds), removing the **Fresh breastmilk** option from **Bottle feed**.
- Set **Bagged** as the default source in the **Bottle feed** modal.
- Reverted the **Breastfeed** modal to breast-only logging (removed bag and bottle source fields).
- Updated event and milk bank modal save buttons to **Save Event** and **Save Milk Bank**.

## Fixed
- Both **Pump** Quick Log and **Pump timer -> Log** now add pumped mL to the milk bank (capped at `180` mL per bag) for **Bagged** and **Bottled**, deduct empty bags only for **Bagged**, and leave stock unchanged for **Fed immediately**.
- **Bottle feed** now deducts from the milk bank only for **Bagged** and **Bottled**, and never deducts for **Formula**.
- Restored missing **Other Supplies** helpers (`openOtherSupplyModal`, `renderOtherSupplies`, `adjustOtherSupply`) and scoped supplies JSON import/export functions.
- Fixed `renderDiaperStock()` referencing an out-of-scope variable, replaced the undefined `syncMilkBank()` call with `syncMilkTotals()`, and removed the duplicate closing `});` after the `pump-btn-log` listener.

## [1.3.2] - 2026-12-27

### Added
- **Custom / Non-Standard Vaccines:** Added a **+ Custom Vax** button and modal on the Health tab to log non-standard vaccines with vaccine/disease name, manufacturer/brand, lot/batch number, date administered, expiration date, injection site/route, and notes.
- **Custom Vaccine Display & Export:** Custom vaccines now render in their own section at the top of **Health -> Immunizations** (tap to edit or delete) and export to the Pediatrician CSV with brand, lot, site, and expiration details.
- **Expanded 0–24 Month Schedules (`DE` / `US` / `CH`):** Added missing milestones across `SCHEDULE_DEFS`, including:
  - **Immunizations:** RSV monoclonal antibody (`Nirsevimab`), MMR #2 & Varicella #2, MenB series (`DE` / `CH`), Hepatitis A #1–#2 (`US`), and MenACWY (`CH` 24m).
  - **Checkups:** `U7` (21–24m `DE`), well-child visits at 15m, 18m, and 24m (`US`), and `Vorsorge 18M` / `24M` (`CH`).
  - **Dental:** 24-month dental checkups for `US` and `CH`.

### Changed
- **Storage & Backup Naming:** Updated `STORAGE_KEY` from `baby_os_state_v5` to `babyops_state_v5`, and updated backup/CSV export filename prefixes from `baby-os-` to `babyops-`.
- **Version Bump:** Updated `<title>`, `defaultState().version`, and the Settings modal version label to `1.3.2`.

## [1.3.1] - 2026-12-27

### Added
- **Version in Settings:** Added a small version number label (`v1.3.1`) at the top of the **Settings, Kids & Backup** modal.

### Changed
- **Renamed to babyOPS:** Updated the add-on name, slug (`babyops`), folder (`babyops/`), UI text, and backup filenames from Baby OS / `baby_os` to **babyOPS** / `babyops`.
- **Feed Timer Display:** Changed the Feed Timer tile clock to count **up** (`MM:SS`) as elapsed time during an active feed instead of counting down from the feed interval.
- **Next Feed Countdown:** Updated the top **Next Feed Countdown** card to start counting down from the **beginning** of the feed (`feedStartedAt`) rather than after the feed is logged.

## [1.3.0] - 2026-12-27

### Added
- **Supplies Tab (`Supplies`):** New bottom-navigation tab after Health displaying multi-size diaper inventory (Newborn through Size 5) with quick `-1` / `+10` adjustments, default size badge, low-stock badges, and a Breast Milk Bags summary card.
- **2-Column Home Stock Cards:** Added side-by-side **Diapers** and **Milk Bags** inventory cards on the Home tab with quick `+10` / `+5` restock buttons and low-stock alerts.
- **Multi-Size Diaper Tracking:** Updated diaper stock modal and logging to track counts per diaper size while auto-deducting 1 from the selected default size on diaper log.
- **Feed-Start Countdown Logic:** Added `feedStartedAt` tracking on the feed timer so the top **Next Feed Countdown** card immediately counts down from the beginning of a feed rather than after logging.

### Changed
- **Feed Timer Display:** Reverted the Feed Timer tile clock to count **up** (`MM:SS`) as elapsed time since the current feed started while the top countdown card tracks remaining time until the next feed.
- **Navigation Bar:** Updated bottom navigation grid to 5 columns to fit `Home`, `Timeline`, `Growth`, `Health`, and `Supplies`.

### Fixed
- Removed stray formatting characters (` ``` ` / `''''`) from `index.html` after the Milk Bags card and end of file.
- Kept existing `/data/baby_os_state.json` persistence, API endpoints, and `sensor.baby_os_*` / `binary_sensor.baby_os_*` entities unchanged.