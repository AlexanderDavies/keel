// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureOrders",
    dependencies: [
        .package(path: "../OrdersUI"),
        .package(url: "https://github.com/groue/GRDB.swift", exact: "7.0.0"),
    ],
    targets: [
        .target(name: "OrdersFeatureOrders", dependencies: [
            .product(name: "OrdersUI", package: "OrdersUI"),
        ]),
        .testTarget(name: "OrdersFeatureOrdersTests", dependencies: ["OrdersFeatureOrders"]),
    ]
)
