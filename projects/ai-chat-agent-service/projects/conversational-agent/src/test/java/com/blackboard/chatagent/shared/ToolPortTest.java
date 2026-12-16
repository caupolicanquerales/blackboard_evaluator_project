package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import reactor.core.publisher.Mono;
import reactor.test.StepVerifier;

class ToolPortTest {

    private static final class FakeToolPort implements ToolPort {
        private int calls;

        @Override
        public Mono<String> execute(String toolName, String arguments) {
            if (toolName == null || toolName.isBlank()) {
                return Mono.error(new IllegalArgumentException("toolName must not be blank"));
            }
            calls++;
            return Mono.just("result:" + toolName + ":" + arguments);
        }
    }

    @Test
    void execute_validToolName_emitsResultOnce() {
        ToolPort port = new FakeToolPort();

        StepVerifier.create(port.execute("search", "{\"q\":\"x\"}"))
                .expectNext("result:search:{\"q\":\"x\"}")
                .verifyComplete();
    }

    @Test
    void execute_validToolName_invokesToolExactlyOncePerSubscription() {
        FakeToolPort port = new FakeToolPort();

        StepVerifier.create(port.execute("search", "{}")).expectNextCount(1).verifyComplete();

        assertThat(port.calls).isEqualTo(1);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", " ", "   ", "\t"})
    void execute_blankToolName_errorsWithIllegalArgumentException(String toolName) {
        ToolPort port = new FakeToolPort();

        StepVerifier.create(port.execute(toolName, "{}"))
                .expectError(IllegalArgumentException.class)
                .verify();
    }

    @Test
    void execute_nullToolName_errorsWithIllegalArgumentException() {
        ToolPort port = new FakeToolPort();

        StepVerifier.create(port.execute(null, "{}"))
                .expectError(IllegalArgumentException.class)
                .verify();
    }
}
