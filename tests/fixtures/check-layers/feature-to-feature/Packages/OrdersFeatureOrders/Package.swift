// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureOrders",
    dependencies: [
        .package(path: "../OrdersUI"),
        .package(path: "../OrdersFeatureHome"),
    ],
    targets: [
        .target(name: "OrdersFeatureOrders", dependencies: [
            .product(name: "OrdersUI", package: "OrdersUI"),
            .product(name: "OrdersFeatureHome", package: "OrdersFeatureHome"),
        ]),
        .testTarget(name: "OrdersFeatureOrdersTests", dependencies: ["OrdersFeatureOrders"]),
    ]
)
