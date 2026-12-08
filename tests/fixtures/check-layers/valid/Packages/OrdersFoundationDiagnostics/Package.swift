// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationDiagnostics",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersFoundationDiagnostics", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersFoundationDiagnosticsTests", dependencies: ["OrdersFoundationDiagnostics"]),
    ]
)
