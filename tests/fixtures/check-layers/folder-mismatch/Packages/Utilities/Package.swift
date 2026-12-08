// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFoundationUtilities",
    dependencies: [
    ],
    targets: [
        .target(name: "OrdersFoundationUtilities", dependencies: [
        ]),
        .testTarget(name: "OrdersFoundationUtilitiesTests", dependencies: ["OrdersFoundationUtilities"]),
    ]
)
