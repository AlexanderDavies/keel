---
name: screens-and-design-system
description: Use when building or changing an iOS screen, such as SwiftUI views, Observable view models, display models and mappers, NavigationStack routes and routers, previews, or the design system package (tokens, components, snapshot tests).
paths: ["app/**"]
---

Carries guide §5, §13.

# iOS app — screens and the design system

> § numbers are sections of the iOS architecture guide, carried here whole; the plugin README maps each section
> to its skill. `<App>` is the app's name.

The guide's code for every §5 subsection — view, view model, display model, route, router, navigation stack,
preview — is in [references/examples.md](references/examples.md); read it with the rules below.

## 5. Presentation

SwiftUI + Observation. No `ObservableObject`/Combine for new code. One view model per screen.

### 5.1 Views are dumb

A view holds its view model in `@State`, renders it, and forwards intents (`.task`, `.refreshable`,
`.onDisappear`) — code: [references/examples.md](references/examples.md) (§5.1).

### 5.2 `@MainActor @Observable` view models

Local first, then sync; a retained updates task started once and cancelled in `stop()`; offline and errors
become state, never swallowed — code: [references/examples.md](references/examples.md) (§5.2).

### 5.3 Display models
Map domain → `*DisplayModel` (formatted dates, localized status, resolved styling) in a mapper outside the view
and view model. Relative dates come from one formatter with an injected clock, calendar, and locale.

`OrderDisplayModel` carries its own `accessibilityLabel` (§12.1) — code:
[references/examples.md](references/examples.md) (§5.3).

### 5.4 Navigation — `NavigationStack` + enum routes

An enum `Route` per feature and an `@MainActor @Observable` `Router` owning `path`; the screen root maps
routes to views through the factory — code: [references/examples.md](references/examples.md) (§5.4).

Routes are also the deep-link target (§11.4).

### 5.5 Previews with fakes
Every screen has `#Preview`s built from fakes for the key states — loading, empty, populated, offline, error,
large Dynamic Type, dark mode. The same fakes the tests use; never live services.

Code: [references/examples.md](references/examples.md) (§5.5).

### 5.6 Refuse
Logic or formatting in views; `ObservableObject` for new screens; wire types in views; massive view models;
deep children mutating navigation; view models allocated in `body`.

> **Keel note (not guide text):** a screen showing the user's data keeps the stored data on screen, with an
> error affordance (banner or inline retry), when a refresh fails. The skeleton's Home replaces a stale server
> status with the error state only because it is a health probe — a stale "server is up" would mislead.

> **In this project:** `<App>FeatureHome` — `HomeView`, `HomeViewModel` (`State`: `loading`, `loaded`,
> `failed`), `StatusDisplay` + `StatusDisplayMapper`, `HomeRoute` + `HomeRouter`; `RootView` owns the
> `NavigationStack`. SwiftLint bans `ObservableObject`.

## 13. Design system (`<App>UI`)

### 13.1 The package
Components (rows, buttons, banners, status glyphs, empty states) and tokens live in `<App>UI`. Features compose
them; they never fork or restyle them. `<App>UI` imports no Data/Feature package.

### 13.2 Tokens
Colour (light + dark, contrast-checked), type styles (Dynamic Type), spacing grid, radii, status visuals. The
source of truth is `docs/specs/capabilities/design-tokens/spec.md` (and the change design that introduced it);
`<App>UI` implements it.

### 13.3 Snapshot tests
Every component: light + dark + accessibility sizes, stable injected inputs.

### 13.4 Refuse
Ad-hoc colours/fonts/spacing; forked components; logic in `<App>UI`; duplicating spec values in docs.

> **In this project:** `<App>UI` ships `ColorToken`, `TypeToken`, `Spacing`, `EmptyState`, `ErrorState` and
> `OfflineBanner`; `ComponentSnapshotTests` records each in light, dark and accessibility size.
