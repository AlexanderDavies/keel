// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationNetwork",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
    ],
    targets: [
        .target(name: "OrdersFoundationNetwork", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
        ]),
        .testTarget(name: "OrdersFoundationNetworkTests", dependencies: ["OrdersFoundationNetwork"]),
    ]
)
