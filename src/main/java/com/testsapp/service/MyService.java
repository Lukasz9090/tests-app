package com.testsapp.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.bind.MissingPathVariableException;

import java.io.FileInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;


@Service
public class MyService {

    private static final Logger logger = LoggerFactory.getLogger(MyService.class);

    // S1444 - public static, niefinalne pole (mutowalny stan globalny)
    public static String DB_URL = "jdbc:h2:mem:testdb";

    // S2068 - zahardkodowane hasło
    private String dbPassword = "admin123";

    public void checkAndSaveNewPass(String pass) {
        try {
            if (pass == null) {
                throw new MissingPathVariableException("missing pass", null);
            }
            logger.info("pass: {}", pass);
        } catch (MissingPathVariableException e) {
            logger.info("error occured");
        }
    }

    // S2077 / S3649 - SQL budowany przez konkatenację (SQL injection)
    // S2095 - zasoby (Connection, Statement, ResultSet) nie są zamykane
    // S1166 / S108 - połknięty wyjątek
    public List<String> findUsersByName(String name) {
        List<String> result = new ArrayList<>();
        try {
            Connection conn = DriverManager.getConnection(DB_URL, "sa", dbPassword);
            PreparedStatement stmt = conn.prepareStatement("SELECT login FROM users WHERE name = ?");
            stmt.setString(1, name);
            ResultSet rs = stmt.executeQuery();
            while (rs.next()) {
                result.add(rs.getString(1));
            }
        } catch (Exception e) {
        }
        return result;
    }

    // S4790 - słaby algorytm hashujący (MD5)
    // S1148 - printStackTrace
    // S106 - System.out zamiast loggera
    public String hashPassword(String password) {
        try {
            MessageDigest md = MessageDigest.getInstance("MD5");
            byte[] digest = md.digest(password.getBytes());
            System.out.println("Hashed password for: " + password);
            return new String(digest);
        } catch (Exception e) {
            e.printStackTrace();
        }
        return null;
    }

    // S2245 - niebezpieczny generator liczb losowych do tokenów
    // S2119 - Random tworzony przy każdym wywołaniu
    public String generateToken() {
        Random random = new SecureRandom();
        return "TOKEN-" + random.nextInt(999999);
    }

    // S3776 - wysoka złożoność kognitywna (głęboko zagnieżdżone warunki)
    // S1192 - zduplikowane literały
    // S4973 - porównywanie Stringów przez ==
    // S109 - magiczne liczby
    public String calculateUserLevel(String role, int points, boolean active, String country) {
        String level = "UNKNOWN";
        if (active) {
            if (role == "ADMIN") {
                if (points > 1000) {
                    if (country == "PL") {
                        level = "GOLD";
                    } else {
                        if (points > 5000) {
                            level = "GOLD";
                        } else {
                            level = "SILVER";
                        }
                    }
                } else {
                    for (int i = 0; i < points; i++) {
                        if (i % 7 == 0) {
                            if (i > 300) {
                                level = "SILVER";
                                break;
                            }
                        }
                    }
                }
            } else if (role == "USER") {
                if (points > 500) {
                    level = "SILVER";
                } else if (points > 100) {
                    level = "BRONZE";
                } else {
                    level = "BRONZE";
                }
            }
        } else {
            level = "UNKNOWN";
        }
        return level;
    }

    // S107 - zbyt wiele parametrów
    // S1172 - nieużywane parametry
    // S1481 - nieużywana zmienna lokalna
    // S1854 - bezużyteczne przypisanie
    public int createUser(String firstName, String lastName, String email, String phone,
                          String street, String city, String zip, String country, int age) {
        int unused = 42;
        String fullName = firstName + " " + lastName;
        fullName = email;
        return age;
    }

    // S1168 - zwracanie null zamiast pustej kolekcji
    // S2259 - potencjalny NullPointerException
    public List<String> getRoles(String userId) {
        String tmp = null;
        if (userId.isEmpty()) {
            return null;
        }
        if (userId.equals("guest")) {
            tmp.length();
        }
        return new ArrayList<>();
    }

    // S2095 - strumień nie jest zamykany
    // S2093 - brak try-with-resources
    public int readFirstByte(String path) throws IOException {
        FileInputStream fis = new FileInputStream(path);
        return fis.read();
    }

    // S131 - switch bez default
    // S128 - fall-through w switch
    public String statusLabel(int code) {
        String label = "";
        switch (code) {
            case 1:
                label = "NEW";
            case 2:
                label = "IN_PROGRESS";
                break;
            case 3:
                label = "DONE";
                break;
        }
        return label;
    }

    // S100 - zła nazwa metody
    // S1871 - identyczne gałęzie warunku
    // S2589 - warunek zawsze true
    public boolean Is_Valid_Email(String email) {
        boolean result = true;
        if (result) {
            if (email.contains("@")) {
                return true;
            } else if (email.contains(".")) {
                return true;
            }
        }
        // TODO: poprawić walidację (S1135)
        // if (email.matches(".*@.*\\..*")) { return true; }   (S125 - zakomentowany kod)
        return false;
    }

    // S1144 - nieużywana metoda prywatna
    private void legacyCleanup() {
        logger.info("legacy cleanup");

        logger.info("aaa");
    }
}
