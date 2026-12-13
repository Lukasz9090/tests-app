package com.testsapp.controller;

import com.testsapp.domain.AppointmentStatus;
import com.testsapp.dto.AppointmentResponse;
import com.testsapp.service.MyService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/my")
public class MyController {

    private static final Logger logger = LoggerFactory.getLogger(MyController.class);

    // S6813 - wstrzykiwanie przez pole zamiast przez konstruktor
    @Autowired
    private MyService myService;

    // S6856 - placeholder {pass} w ścieżce bez @PathVariable
    @GetMapping("/password/{pass}")
    public void list(
            @RequestParam(required = true) String pass
    ) {
        myService.checkAndSaveNewPass(pass);
    }

    // S3752 - @RequestMapping bez określenia metody HTTP (CSRF hotspot)
    // S5145 - logowanie danych od użytkownika (log injection)
    @RequestMapping("/users")
    public List<String> findUsers(@RequestParam String name) {
        logger.info("Searching users: " + name);
        return myService.findUsersByName(name);
    }

    // Operacja zmieniająca stan wywoływana GET-em, zwracanie hasha hasła w odpowiedzi
    @GetMapping("/hash")
    public String hash(@RequestParam String password) {
        return myService.hashPassword(password);
    }

    // S2221 / S1181 - łapanie Throwable
    // S1166 - wyjątek połknięty, zwracany komunikat błędu do klienta
    @GetMapping("/level/{role}")
    public String level(@PathVariable String role, @RequestParam int points) {
        try {
            return myService.calculateUserLevel(role, points, true, "PL");
        } catch (Throwable t) {
            return "Error: " + t.getMessage();
        }
    }

    // S1192 / S1871 - zduplikowane bloki kodu
    @GetMapping("/token")
    public String token(@RequestParam(required = false) String type) {
        if (type == null) {
            String token = myService.generateToken();
            logger.info("Generated token");
            return token;
        } else if (type.equals("admin")) {
            String token = myService.generateToken();
            logger.info("Generated token");
            return token;
        } else {
            String token = myService.generateToken();
            logger.info("Generated token");
            return token;
        }
    }

    // S1186 - pusta metoda bez komentarza
    @GetMapping("/ping")
    public void ping() {
    }
}
