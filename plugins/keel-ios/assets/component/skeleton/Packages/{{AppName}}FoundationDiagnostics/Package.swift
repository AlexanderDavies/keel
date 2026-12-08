// swift-tools-version: 6.0
import PackageDescription

// Foundation: os.Logger factory and signposts. Depends on nothing.
let package = Package(
    name: "{{AppName}}FoundationDiagnostics",
    defaultLocalization: "en",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "{{AppName}}FoundationDiagnostics", targets: ["{{AppName}}FoundationDiagnostics"]),
    ],
    targets: [
        .target(name: "{{AppName}}FoundationDiagnostics"),
        .testTarget(
            name: "{{AppName}}FoundationDiagnosticsTests",
            dependencies: ["{{AppName}}FoundationDiagnostics"]
        ),
    ]
)
