// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationAuth",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFoundationNetwork"),
    ],
    targets: [
        .target(name: "OrdersFoundationAuth", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
        ]),
        .testTarget(name: "OrdersFoundationAuthTests", dependencies: ["OrdersFoundationAuth"]),
    ]
)
