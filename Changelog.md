# Changelog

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