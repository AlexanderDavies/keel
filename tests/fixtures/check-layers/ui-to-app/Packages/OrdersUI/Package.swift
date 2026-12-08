// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersUI",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../Orders"),
    ],
    targets: [
        .target(name: "OrdersUI", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "Orders", package: "Orders"),
        ]),
        .testTarget(name: "OrdersUITests", dependencies: ["OrdersUI"]),
    ]
)
