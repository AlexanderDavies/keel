// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationStorage",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFoundationDiagnostics"),
    ],
    targets: [
        .target(name: "OrdersFoundationStorage", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersFoundationDiagnostics", package: "OrdersFoundationDiagnostics"),
        ]),
        .testTarget(name: "OrdersFoundationStorageTests", dependencies: ["OrdersFoundationStorage"]),
    ]
)
