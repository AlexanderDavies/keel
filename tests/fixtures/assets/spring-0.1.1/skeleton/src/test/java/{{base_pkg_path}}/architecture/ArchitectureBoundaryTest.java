package {{base_pkg}}.architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static org.assertj.core.api.Assertions.assertThat;

import {{base_pkg}}.{{AppName}}Application;
import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import org.junit.jupiter.api.Test;

@AnalyzeClasses(packagesOf = {{AppName}}Application.class)
class ArchitectureBoundaryTest {

  @Test
  void importsProductionClasses() {
    JavaClasses classes = new ClassFileImporter().importPackagesOf({{AppName}}Application.class);

    assertThat(classes.contain({{AppName}}Application.class)).isTrue();
  }

  @ArchTest
  static final ArchRule domainIsIsolated =
      noClasses()
          .that()
          .resideInAPackage("..domain..")
          .and()
          .resideOutsideOfPackage("..domain.event..")
          .should()
          .dependOnClassesThat()
          .resideInAnyPackage(
              "org.springframework..",
              "jakarta..",
              "com.fasterxml..",
              "tools.jackson..",
              "org.hibernate..")
          .because("domain must be pure Java");

  @ArchTest
  static final ArchRule useCasesDoNotDependOnAdapters =
      noClasses()
          .that()
          .resideInAPackage("..usecase..")
          .should()
          .dependOnClassesThat()
          .resideInAPackage("..adapter..")
          .allowEmptyShould(true)
          .because("use cases depend on ports, never on adapters");
}
