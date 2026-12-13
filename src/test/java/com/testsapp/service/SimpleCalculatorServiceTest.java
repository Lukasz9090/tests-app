package com.testsapp.service;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class SimpleCalculatorServiceTest {

    private final SimpleCalculatorService service = new SimpleCalculatorService();

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("add returns the sum of its two integer inputs")
    void shouldReturnSumWhenAddingIntegers() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        int result = service.add(7, 5);

        // then
        assertThat(result).isEqualTo(12);
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("subtract returns the difference of its two integer inputs")
    void shouldReturnDifferenceWhenSubtractingIntegers() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        int result = service.subtract(7, 5);

        // then
        assertThat(result).isEqualTo(2);
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("multiply returns the product of its two integer inputs")
    void shouldReturnProductWhenMultiplyingIntegers() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        int result = service.multiply(7, 5);

        // then
        assertThat(result).isEqualTo(35);
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     * tc-agent-note: human-confirmed: freeze Java integer division, including truncation toward zero, as current behaviour
     */
    @Test
    @DisplayName("divide returns the integer quotient for a non-zero divisor")
    void shouldReturnIntegerQuotientWhenDivisorIsNonZero() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        int result = service.divide(7, 2);

        // then
        assertThat(result).isEqualTo(3);
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("divide rejects a zero divisor with IllegalArgumentException and the current message")
    void shouldThrowIllegalArgumentExceptionWhenDivisorIsZero() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when & then
        assertThatThrownBy(() -> service.divide(7, 0))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessage("Divider cannot be zero");
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     * tc-agent-note: human-confirmed: freeze null result for reverseString(null) as current behaviour
     */
    @Test
    @DisplayName("reverseString returns null for a null value")
    void shouldReturnNullWhenReversingNullValue() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        String result = service.reverseString(null);

        // then
        assertThat(result).isNull();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("reverseString reverses a multi-character value through the swap loop")
    void shouldReverseCharactersWhenValueHasMultipleCharacters() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        String result = service.reverseString("hello");

        // then
        assertThat(result).isEqualTo("olleh");
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("reverseString returns an empty value unchanged when the swap loop has no iterations")
    void shouldReturnEmptyValueWhenReversingEmptyValue() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        String result = service.reverseString("");

        // then
        assertThat(result).isEmpty();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     * tc-agent-note: human-confirmed: freeze false result for isPalindrome(null) as current behaviour
     */
    @Test
    @DisplayName("isPalindrome returns false for a null value")
    void shouldReturnFalseWhenCheckingNullPalindromeValue() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isPalindrome(null);

        // then
        assertThat(result).isFalse();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     * tc-agent-note: human-confirmed: freeze case-insensitive palindrome comparison as current behaviour
     */
    @Test
    @DisplayName("isPalindrome accepts a palindrome despite character-case differences")
    void shouldReturnTrueWhenPalindromeDiffersOnlyByCase() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isPalindrome("Level");

        // then
        assertThat(result).isTrue();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("isPalindrome returns false for a non-palindromic value")
    void shouldReturnFalseWhenValueIsNotPalindrome() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isPalindrome("hello");

        // then
        assertThat(result).isFalse();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("isEven returns true for an even integer")
    void shouldReturnTrueWhenNumberIsEven() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isEven(4);

        // then
        assertThat(result).isTrue();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("isEven returns false for an odd integer")
    void shouldReturnFalseWhenNumberIsOdd() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isEven(5);

        // then
        assertThat(result).isFalse();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     * tc-agent-note: human-confirmed: freeze true result from isOdd for a non-zero remainder as current behaviour
     */
    @Test
    @DisplayName("isOdd returns true when the input is an odd integer")
    void shouldReportOddWhenNumberIsOdd() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isOdd(5);

        // then
        assertThat(result).isTrue();
    }

    /**
     * AI-generated test. Characterizes current behaviour of SimpleCalculatorService (a freeze, not a spec).
     *
     * tc-agent-mode: characterization, interactive: true
     * tc-agent-characterizes: SimpleCalculatorService@4988765
     */
    @Test
    @DisplayName("isOdd returns false when the input is an even integer")
    void shouldReportOddWhenNumberIsEven() {
        // given
        SimpleCalculatorService service = new SimpleCalculatorService();

        // when
        boolean result = service.isOdd(4);

        // then
        assertThat(result).isFalse();
    }

}
