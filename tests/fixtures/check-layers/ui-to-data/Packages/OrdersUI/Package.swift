// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersUI",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersDataOrders"),
    ],
    targets: [
        .target(name: "OrdersUI", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersDataOrders", package: "OrdersDataOrders"),
        ]),
        .testTarget(name: "OrdersUITests", dependencies: ["OrdersUI"]),
    ]
)
