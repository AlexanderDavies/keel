import OrdersDataHome
import OrdersFeatureHome

/// Builds each screen's view model from the environment (guide §4.4); views never construct their collaborators.
@MainActor
struct ViewModelFactory {
    let environment: AppEnvironment

    func signIn() -> SignInViewModel {
        SignInViewModel(auth: environment.auth)
    }

    func home() -> HomeViewModel {
        HomeViewModel(
            client: environment.homeClient,
            repository: environment.statusRepository,
            mapper: StatusDisplayMapper()
        )
    }
}
