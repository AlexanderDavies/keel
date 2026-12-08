// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationNetwork",
    dependencies: [
        .package(path: "../OrdersFoundationUtilities"),
        .package(path: "../OrdersFoundationDiagnostics"),
    ],
    targets: [
        .target(name: "OrdersFoundationNetwork", dependencies: [
            .product(name: "OrdersFoundationUtilities", package: "OrdersFoundationUtilities"),
            .product(name: "OrdersFoundationDiagnostics", package: "OrdersFoundationDiagnostics"),
        ]),
        .testTarget(name: "OrdersFoundationNetworkTests", dependencies: ["OrdersFoundationNetwork"]),
    ]
)
