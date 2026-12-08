// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersDataOrders",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFeatureOrders"),
    ],
    targets: [
        .target(name: "OrdersDataOrders", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersFeatureOrders", package: "OrdersFeatureOrders"),
        ]),
        .testTarget(name: "OrdersDataOrdersTests", dependencies: ["OrdersDataOrders"]),
    ]
)
