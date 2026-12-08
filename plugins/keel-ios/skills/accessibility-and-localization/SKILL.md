---
name: accessibility-and-localization
description: Use when adding or changing anything a user sees or hears in the iOS app, such as accessibility labels, Dynamic Type, contrast, motion, hit targets, String Catalogs, plurals, locale-aware formatting or accessibility audits.
paths: ["app/**"]
---

Carries guide §12.

# iOS app — accessibility & localization

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

## 12. Accessibility & localization

### 12.1 Accessibility
- Every interactive element has a meaningful label; decorative images are hidden; related elements are
  grouped (`.accessibilityElement(children: .combine)`). Labels come from the display model.
- **Dynamic Type everywhere** — design-system text styles only, layouts that reflow at accessibility sizes.
- Colour contrast comes from tokens that meet WCAG AA; information is never conveyed by colour alone.
- Respect Reduce Motion and Reduce Transparency.
- Hit targets ≥ 44×44 pt.
- Stable `accessibilityIdentifier`s for XCUITest.

### 12.2 Localization
- **String Catalogs** (`Localizable.xcstrings`) per package; no hard-coded user-facing strings.
- Whole sentences with interpolation, never concatenated fragments; pluralisation via the catalog.
- Dates, numbers, and currency through locale-aware formatters with injected locale.
- Layouts tolerate longer strings and right-to-left.

### 12.3 Testing
Snapshot tests at default and accessibility sizes, light and dark; XCUITest runs
`performAccessibilityAudit()` on each main screen; a pseudo-language run checks truncation.

### 12.4 Refuse
Fixed font sizes; colour-only status; unlabeled icon buttons; concatenated strings; formatters without locale.

> **In this project:** each package with user-facing text has its own `Localizable.xcstrings`;
> `HomeUITests` runs `performAccessibilityAudit()` on Home; `<App>UI` snapshots include an accessibility size.
