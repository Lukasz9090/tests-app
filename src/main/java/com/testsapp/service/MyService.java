package com.testsapp.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.bind.MissingPathVariableException;


@Service
public class MyService {

    private static final Logger logger = LoggerFactory.getLogger(MyService.class);

    public void checkAndSaveNewPass(String pass) throws MissingPathVariableException {
        try {
            if (pass == null) {
                throw new MissingPathVariableException("missing pass", null);
            }
            logger.info("pass: {}", pass);
        } catch (MissingPathVariableException e) {
            logger.info("error occured");
        }


    }
}
