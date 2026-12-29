# Changelog

## [1.3.4] - 2026-12-29

### Changed
- **Version Bump:** Updated `config.yaml`, `<title>`, `defaultState().version`, and the Settings modal label to `1.3.4`.
- **Dark Mode Default & Flash Prevention:** Defaulted theme state to dark mode and injected an early inline theme loader before styles render to prevent light-mode flash on load.
- **Feed Countdown Reset:** Updated feed timer start/reset handling so each feeding stamps a fresh start time instead of retaining a stale `feedStartedAt`.

