package com.testsapp.service;

import org.junit.jupiter.api.Disabled;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class MyServiceTest {

    private final MyService service = new MyService();

    /**
     * AI-generated test. Mode: characterization, interactive: false
     */
    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = {"KEY-1"})
    @DisplayName("findUsersByName returns an empty, non-null list when the database connection cannot be opened (the exception is swallowed)")
    void shouldReturnEmptyUserListWhenDatabaseConnectionFails(String name) {
        // given
        String userName = name;

        // when
        List<String> result = service.findUsersByName(userName);

        // then
        assertThat(result).isNotNull().isEmpty();
    }

    /**
     * AI-generated placeholder. Mode: characterization, interactive: false
     */
    @Test
    @Disabled("AI deferred: no JDBC driver for jdbc:h2:mem:testdb is on the classpath (pom.xml has no H2 dependency) and the connection still comes from static DriverManager.getConnection with no injectable DataSource; the PreparedStatement change adds no seam. Needs an injected DataSource/JdbcTemplate or an H2 test dependency")
    @DisplayName("findUsersByName returns the login of every row whose name matches")
    void shouldReturnMatchingLoginsWhenUsersWithNameExist() {
    }

    /**
     * AI-generated test. Mode: characterization, interactive: false
     */
    @Test
    @DisplayName("generateToken returns 'TOKEN-' followed by a non-negative integer below 999999 drawn from a fresh java.util.Random")
    void shouldReturnTokenPrefixedNumberWhenGeneratingToken() {
        // given
        String prefix = "TOKEN-";

        // when
        String token = service.generateToken();

        // then
        assertThat(token)
                .startsWith(prefix)
                .satisfies(t -> assertThat(Integer.parseInt(t.substring(prefix.length()))).isBetween(0, 999998));
    }
}
