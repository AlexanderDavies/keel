// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersWidgets",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersWidgets", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersWidgetsTests", dependencies: ["OrdersWidgets"]),
    ]
)
