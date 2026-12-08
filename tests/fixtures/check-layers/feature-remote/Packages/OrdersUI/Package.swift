// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersUI",
    dependencies: [
    ],
    targets: [
        .target(name: "OrdersUI", dependencies: [
        ]),
        .testTarget(name: "OrdersUITests", dependencies: ["OrdersUI"]),
    ]
)
