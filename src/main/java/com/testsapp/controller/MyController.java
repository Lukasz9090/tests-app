package com.testsapp.controller;

import com.testsapp.domain.AppointmentStatus;
import com.testsapp.dto.AppointmentResponse;
import com.testsapp.service.MyService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/my")
public class MyController {

    @Autowired
    private MyService myService;

    @GetMapping("/password/{pass}")
    public List<AppointmentResponse> list(
            @RequestParam(required = true) String pass
    ) {
        return myService.checkAndSaveNewPass(pass);
    }
}
