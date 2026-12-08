// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationNetwork",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersDataOrders"),
    ],
    targets: [
        .target(name: "OrdersFoundationNetwork", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersDataOrders", package: "OrdersDataOrders"),
        ]),
        .testTarget(name: "OrdersFoundationNetworkTests", dependencies: ["OrdersFoundationNetwork"]),
    ]
)
