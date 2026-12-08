// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersDataOrders",
    dependencies: [
        .package(path: "../OrdersFoundationStorage"),
        .package(path: "../OrdersFoundationNetwork"),
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersDataOrders", dependencies: [
            .product(name: "OrdersFoundationStorage", package: "OrdersFoundationStorage"),
            .product(name: "OrdersFoundationNetwork", package: "OrdersFoundationNetwork"),
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersDataOrdersTests", dependencies: ["OrdersDataOrders"]),
    ]
)
