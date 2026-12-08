// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersDataOrders",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersDataOrders", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersDataOrdersTests", dependencies: ["OrdersDataOrders"]),
    ]
)
