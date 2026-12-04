package {{base_pkg}}.domain;

/** Base type for business-rule violations raised by the domain model; plain Java, no framework. */
public class DomainException extends RuntimeException {

  private static final long serialVersionUID = 1L;

  /**
   * Creates a domain exception.
   *
   * @param message what rule was violated
   */
  public DomainException(String message) {
    super(message);
  }
}
