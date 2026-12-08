// swift-tools-version: 6.0
import PackageDescription

// Foundation: the HTTP transport, the server envelope, typed API errors and retries. Depends on nothing.
let package = Package(
    name: "{{AppName}}FoundationNetwork",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FoundationNetwork", targets: ["{{AppName}}FoundationNetwork"]),
    ],
    targets: [
        .target(name: "{{AppName}}FoundationNetwork"),
        .testTarget(
            name: "{{AppName}}FoundationNetworkTests",
            dependencies: ["{{AppName}}FoundationNetwork"]
        ),
    ]
)
