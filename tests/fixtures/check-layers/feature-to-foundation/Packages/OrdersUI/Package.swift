// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersUI",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersUI", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersUITests", dependencies: ["OrdersUI"]),
    ]
)
