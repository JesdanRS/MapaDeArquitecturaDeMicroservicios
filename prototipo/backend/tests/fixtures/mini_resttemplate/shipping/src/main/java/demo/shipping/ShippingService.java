package demo.shipping;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.client.RestTemplate;

public class ShippingService {

    private final RestTemplate restTemplate = new RestTemplate();

    public Item item(String id) {
        return restTemplate.getForObject("http://inventory/items/" + id, Item.class);
    }

    public String track(String code) {
        return restTemplate.getForObject("https://api.tracking.example.com/v1/" + code, String.class);
    }
}

@FeignClient(name = "ghost-service")
interface GhostClient { }
