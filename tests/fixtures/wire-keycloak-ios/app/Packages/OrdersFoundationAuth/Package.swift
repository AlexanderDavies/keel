// swift-tools-version: 6.0
import PackageDescription

// Foundation: sign-in. The AuthService seam and token cache, AppAuth (Authorization Code + PKCE on the identity server's
// hosted page), the session in the Keychain, and the transport that sends the bearer token. AppAuth is pinned here only.
let package = Package(
    name: "OrdersFoundationAuth",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "OrdersFoundationAuth", targets: ["OrdersFoundationAuth"]),
    ],
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFoundationDiagnostics"),
        .package(path: "../OrdersFoundationStorage"),
        .package(path: "../OrdersFoundationNetwork"),
        .package(url: "https://github.com/openid/AppAuth-iOS", exact: "3.1.0"),
    ],
    targets: [
        .target(
            name: "OrdersFoundationAuth",
            dependencies: [
                .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
                .product(name: "OrdersFoundationDiagnostics", package: "OrdersFoundationDiagnostics"),
                .product(name: "OrdersFoundationStorage", package: "OrdersFoundationStorage"),
                .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
                .product(name: "AppAuth", package: "AppAuth-iOS"),
            ]
        ),
        .testTarget(
            name: "OrdersFoundationAuthTests",
            dependencies: [
                "OrdersFoundationAuth",
                .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
                .product(name: "OrdersFoundationStorage", package: "OrdersFoundationStorage"),
                .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
            ]
        ),
    ]
)
