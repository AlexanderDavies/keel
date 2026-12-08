import SnapshotTesting
import SwiftUI
import Testing
import UIKit
@testable import {{AppName}}UI

/// Every component in light, dark and an accessibility text size (guide §13.3). References live in `__Snapshots__/`,
/// recorded on the pinned simulator (`.test-simulator`); a missing reference is recorded and the test fails once.
@MainActor
struct ComponentSnapshotTests {
    enum Variant: String, CaseIterable {
        case light, dark, accessibility
    }

    func assertVariants(
        of view: some View,
        testName: String = #function,
        filePath: StaticString = #filePath,
        line: UInt = #line
    ) {
        for variant in Variant.allCases {
            let traits = UITraitCollection { traits in
                traits.userInterfaceStyle = variant == .dark ? .dark : .light
                traits.preferredContentSizeCategory = variant == .accessibility ? .accessibilityExtraLarge : .large
            }
            let framed = view
                .frame(width: 390)
                .background(ColorToken.background)
                .environment(\.colorScheme, variant == .dark ? .dark : .light)
                .environment(\.dynamicTypeSize, variant == .accessibility ? .accessibility3 : .large)
            assertSnapshot(
                of: framed,
                as: .image(perceptualPrecision: 0.98, layout: .sizeThatFits, traits: traits),
                named: variant.rawValue,
                file: filePath,
                testName: String(testName.prefix { $0 != "(" }),
                line: line
            )
        }
    }

    @Test func offlineBanner() {
        assertVariants(of: OfflineBanner())
    }

    @Test func emptyState() {
        assertVariants(of: EmptyState(title: "Nothing here yet", message: "Saved items appear here.", systemImage: "tray"))
    }

    @Test func errorState() {
        assertVariants(of: ErrorState(title: "Something went wrong", message: "The server couldn't answer.", retry: {}))
    }

    @Test func errorStateWithoutRetry() {
        assertVariants(of: ErrorState(title: "Update required", message: "This version is no longer supported.", retry: nil))
    }
}

struct TokenTests {
    @Test func spacing_isAFourPointGrid() {
        let steps = [Spacing.xSmall, Spacing.small, Spacing.medium, Spacing.large, Spacing.xLarge]

        #expect(steps == [4, 8, 16, 24, 32])
        #expect(Spacing.minimumHitTarget == 44)
    }

    @MainActor
    @Test func colors_resolveDifferentlyInLightAndDark() {
        let light = UITraitCollection(userInterfaceStyle: .light)
        let dark = UITraitCollection(userInterfaceStyle: .dark)

        let tokens = [
            ColorToken.background, ColorToken.surface, ColorToken.textPrimary, ColorToken.textSecondary,
            ColorToken.warningBackground, ColorToken.warningText, ColorToken.success, ColorToken.danger,
        ]
        for token in tokens {
            let color = UIColor(token)
            #expect(color.resolvedColor(with: light) != color.resolvedColor(with: dark))
        }
    }
}
