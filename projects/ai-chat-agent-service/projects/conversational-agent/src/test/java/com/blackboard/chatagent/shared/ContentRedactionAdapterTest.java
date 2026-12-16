package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

class ContentRedactionAdapterTest {

    private static final String MARKER = "[redacted]";
    private static final String SENTINEL_TEXT = "sensitive conversation data";

    private final RedactionPort port = new ContentRedactionAdapter();

    @Test
    void redactField_contentField_returnsMarker() {
        String result = port.redactField("content", "this is " + SENTINEL_TEXT);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_summaryField_returnsMarker() {
        String result = port.redactField("summary", "summary of " + SENTINEL_TEXT);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_summaryTextField_returnsMarker() {
        String result = port.redactField("summaryText", SENTINEL_TEXT);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_messageField_returnsMarker() {
        String result = port.redactField("message", "message with " + SENTINEL_TEXT);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_actorField_passesThrough() {
        String value = "user123";
        String result = port.redactField("actor", value);

        assertThat(result).isEqualTo(value);
    }

    @Test
    void redactField_correlationIdField_passesThrough() {
        String value = "corr-id-456";
        String result = port.redactField("correlationId", value);

        assertThat(result).isEqualTo(value);
    }

    @Test
    void redactField_sessionIdField_passesThrough() {
        String value = "sess-789";
        String result = port.redactField("sessionId", value);

        assertThat(result).isEqualTo(value);
    }

    @Test
    void redactField_nullValue_returnsMarker() {
        String result = port.redactField("actor", null);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void logLine_builtFromRedactedFields_neverContainsSentinelText() {
        String contentRedacted = port.redactField("content", SENTINEL_TEXT);
        String summaryRedacted = port.redactField("summary", SENTINEL_TEXT);
        String messageRedacted = port.redactField("message", SENTINEL_TEXT);
        String actorPassed = port.redactField("actor", "user123");

        String logLine = String.format("actor=%s, content=%s, summary=%s, message=%s",
                actorPassed, contentRedacted, summaryRedacted, messageRedacted);

        assertThat(logLine).doesNotContain(SENTINEL_TEXT);
    }
}
