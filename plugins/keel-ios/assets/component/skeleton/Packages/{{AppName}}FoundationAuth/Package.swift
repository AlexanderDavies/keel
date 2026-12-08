// swift-tools-version: 6.0
import PackageDescription

// Foundation: the sign-in seam (AuthService), the token cache and a fake. AppAuth arrives when `iam` is wired.
let package = Package(
    name: "{{AppName}}FoundationAuth",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FoundationAuth", targets: ["{{AppName}}FoundationAuth"]),
    ],
    dependencies: [
        .package(path: "../{{AppName}}FoundationUtilities"),
    ],
    targets: [
        .target(
            name: "{{AppName}}FoundationAuth",
            dependencies: [.product(name: "{{AppName}}FoundationUtilities", package: "{{AppName}}FoundationUtilities")]
        ),
        .testTarget(
            name: "{{AppName}}FoundationAuthTests",
            dependencies: ["{{AppName}}FoundationAuth"]
        ),
    ]
)
