// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureOrders",
    dependencies: [
        .package(path: "../OrdersDataOrders"),
        .package(path: "../OrdersUI"),
    ],
    targets: [
        .target(name: "OrdersFeatureOrders", dependencies: [
            .product(name: "OrdersDataOrders", package: "OrdersDataOrders"),
            .product(name: "OrdersUI", package: "OrdersUI"),
        ]),
        .testTarget(name: "OrdersFeatureOrdersTests", dependencies: ["OrdersFeatureOrders"]),
    ]
)
