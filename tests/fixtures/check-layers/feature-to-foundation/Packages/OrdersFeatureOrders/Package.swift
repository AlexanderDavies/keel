// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureOrders",
    dependencies: [
        .package(path: "../OrdersUI"),
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersFeatureOrders", dependencies: [
            .product(name: "OrdersUI", package: "OrdersUI"),
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersFeatureOrdersTests", dependencies: ["OrdersFeatureOrders"]),
    ]
)
