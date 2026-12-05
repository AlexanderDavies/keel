package {{base_pkg}};

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class {{AppName}}Application {

  public static void main(String[] args) {
    SpringApplication.run({{AppName}}Application.class, args);
  }
}
