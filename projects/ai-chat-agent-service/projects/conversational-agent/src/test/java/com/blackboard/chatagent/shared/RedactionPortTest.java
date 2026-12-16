package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Set;
import org.junit.jupiter.api.Test;

class RedactionPortTest {

    private static final String MARKER = "[REDACTED]";

    private static final class FakeRedactionPort implements RedactionPort {
        private final Set<String> contentFields = Set.of("content", "message");

        @Override
        public String redactField(String fieldName, String value) {
            if (value == null || contentFields.contains(fieldName)) {
                return MARKER;
            }
            return value;
        }
    }

    private final RedactionPort port = new FakeRedactionPort();

    @Test
    void redactField_contentFieldName_returnsMarker() {
        String result = port.redactField("content", "hello secret");

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_identifierFieldName_returnsValueUnchanged() {
        String result = port.redactField("conversationId", "abc-123");

        assertThat(result).isEqualTo("abc-123");
    }

    @Test
    void redactField_nullValueOnIdentifierField_returnsMarker() {
        String result = port.redactField("conversationId", null);

        assertThat(result).isEqualTo(MARKER);
    }

    @Test
    void redactField_nullValueOnContentField_returnsMarker() {
        String result = port.redactField("content", null);

        assertThat(result).isEqualTo(MARKER);
    }
}
