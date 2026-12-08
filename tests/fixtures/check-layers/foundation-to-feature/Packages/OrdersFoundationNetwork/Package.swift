// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationNetwork",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFeatureOrders"),
    ],
    targets: [
        .target(name: "OrdersFoundationNetwork", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersFeatureOrders", package: "OrdersFeatureOrders"),
        ]),
        .testTarget(name: "OrdersFoundationNetworkTests", dependencies: ["OrdersFoundationNetwork"]),
    ]
)
