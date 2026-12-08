import {{AppName}}DataHome
import {{AppName}}FeatureHome

/// Builds each screen's view model from the environment (guide §4.4); views never construct their collaborators.
@MainActor
struct ViewModelFactory {
    let environment: AppEnvironment

    func home() -> HomeViewModel {
        HomeViewModel(
            client: environment.homeClient,
            repository: environment.statusRepository,
            mapper: StatusDisplayMapper()
        )
    }
}
