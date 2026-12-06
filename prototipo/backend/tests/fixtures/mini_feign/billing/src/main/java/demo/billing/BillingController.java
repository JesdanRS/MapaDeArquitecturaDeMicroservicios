package demo.billing;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/invoices")
public class BillingController {

    @GetMapping("/{id}")
    public Invoice get(@PathVariable String id) { return null; }

    @PostMapping
    public Invoice create(@RequestBody Invoice invoice) { return invoice; }

    @RequestMapping(path = "/{id}", method = RequestMethod.DELETE)
    public void delete(@PathVariable String id) { }

    public void helper() { }
}
