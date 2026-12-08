// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OrdersFeatureHome",
    dependencies: [
        .package(path: "../OrdersUI"),
    ],
    targets: [
        .target(name: "OrdersFeatureHome", dependencies: [
            .product(name: "OrdersUI", package: "OrdersUI"),
        ]),
        .testTarget(name: "OrdersFeatureHomeTests", dependencies: ["OrdersFeatureHome"]),
    ]
)
