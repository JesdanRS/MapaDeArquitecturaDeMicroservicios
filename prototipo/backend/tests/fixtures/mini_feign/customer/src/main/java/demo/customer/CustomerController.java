package demo.customer;

import org.springframework.web.bind.annotation.*;

@RestController
public class CustomerController {

    @GetMapping({"/customers/{id}"})
    public Customer find(@PathVariable String id) { return null; }
}
