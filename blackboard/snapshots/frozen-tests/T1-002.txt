package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class AuditEntryTest {

    private static final Instant NOW = Instant.parse("2024-01-01T00:00:00Z");

    @Test
    void constructor_allValidFields_keepsValues() {
        AuditEntry entry = new AuditEntry("alice", "LOGIN", "SUCCESS", NOW, "req-1");

        assertThat(entry.actor()).isEqualTo("alice");
        assertThat(entry.action()).isEqualTo("LOGIN");
        assertThat(entry.outcome()).isEqualTo("SUCCESS");
        assertThat(entry.occurredAt()).isEqualTo(NOW);
        assertThat(entry.correlationId()).isEqualTo("req-1");
    }

    @Test
    void constructor_nullCorrelationId_isAccepted() {
        AuditEntry entry = new AuditEntry("alice", "LOGIN", "SUCCESS", NOW, null);

        assertThat(entry.correlationId()).isNull();
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    void constructor_blankActor_throwsIllegalArgument(String blank) {
        assertThatThrownBy(() -> new AuditEntry(blank, "LOGIN", "SUCCESS", NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructor_nullActor_throwsIllegalArgument() {
        assertThatThrownBy(() -> new AuditEntry(null, "LOGIN", "SUCCESS", NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    void constructor_blankAction_throwsIllegalArgument(String blank) {
        assertThatThrownBy(() -> new AuditEntry("alice", blank, "SUCCESS", NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructor_nullAction_throwsIllegalArgument() {
        assertThatThrownBy(() -> new AuditEntry("alice", null, "SUCCESS", NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    void constructor_blankOutcome_throwsIllegalArgument(String blank) {
        assertThatThrownBy(() -> new AuditEntry("alice", "LOGIN", blank, NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructor_nullOutcome_throwsIllegalArgument() {
        assertThatThrownBy(() -> new AuditEntry("alice", "LOGIN", null, NOW, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructor_nullOccurredAt_throwsIllegalArgument() {
        assertThatThrownBy(() -> new AuditEntry("alice", "LOGIN", "SUCCESS", null, "r"))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
