// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureOrders",
    dependencies: [
        .package(path: "../OrdersUI"),
    ],
    targets: [
        .target(name: "OrdersFeatureOrders", dependencies: [
            .product(name: "OrdersUI", package: "OrdersUI"),
            .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
        ]),
        .testTarget(name: "OrdersFeatureOrdersTests", dependencies: ["OrdersFeatureOrders"]),
    ]
)
