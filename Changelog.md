# Changelog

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