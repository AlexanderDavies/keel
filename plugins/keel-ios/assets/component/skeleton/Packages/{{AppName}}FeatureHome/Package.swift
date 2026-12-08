// swift-tools-version: 6.0
import PackageDescription

// Feature: the Home screen. Depends only on {{AppName}}UI and Data packages: everything else reaches it through
// {{AppName}}DataHome's public API.
let package = Package(
    name: "{{AppName}}FeatureHome",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FeatureHome", targets: ["{{AppName}}FeatureHome"]),
    ],
    dependencies: [
        .package(path: "../{{AppName}}UI"),
        .package(path: "../{{AppName}}DataHome"),
    ],
    targets: [
        .target(
            name: "{{AppName}}FeatureHome",
            dependencies: [
                .product(name: "{{AppName}}UI", package: "{{AppName}}UI"),
                .product(name: "{{AppName}}DataHome", package: "{{AppName}}DataHome"),
            ],
            resources: [.process("Resources")]
        ),
        .testTarget(
            name: "{{AppName}}FeatureHomeTests",
            dependencies: [
                "{{AppName}}FeatureHome",
                .product(name: "{{AppName}}DataHome", package: "{{AppName}}DataHome"),
            ]
        ),
    ]
)
