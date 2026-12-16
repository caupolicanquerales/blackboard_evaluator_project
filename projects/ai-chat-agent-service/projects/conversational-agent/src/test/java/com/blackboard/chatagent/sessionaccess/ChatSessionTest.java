package com.blackboard.chatagent.sessionaccess;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import org.junit.jupiter.api.Test;

class ChatSessionTest {

    private static final Instant CREATED = Instant.parse("2025-01-01T00:00:00Z");

    private static ChatSession session() {
        return ChatSession.start("s-1", "user-1", "tenant-1", CREATED);
    }

    @Test
    void start_validArguments_fixesOwnerAndVersionZero() {
        ChatSession session = session();

        assertThat(session.sessionId()).isEqualTo("s-1");
        assertThat(session.userId()).isEqualTo("user-1");
        assertThat(session.tenantId()).isEqualTo("tenant-1");
        assertThat(session.createdAt()).isEqualTo(CREATED);
        assertThat(session.version()).isZero();
    }

    @Test
    void permits_exactOwningPair_returnsTrue() {
        assertThat(session().permits("user-1", "tenant-1")).isTrue();
    }

    @Test
    void permits_sameUserDifferentTenant_returnsFalse() {
        assertThat(session().permits("user-1", "tenant-2")).isFalse();
    }

    @Test
    void permits_sameTenantDifferentUser_returnsFalse() {
        assertThat(session().permits("user-2", "tenant-1")).isFalse();
    }

    @Test
    void permits_nullUser_returnsFalse() {
        assertThat(session().permits(null, "tenant-1")).isFalse();
    }

    @Test
    void permits_nullTenant_returnsFalse() {
        assertThat(session().permits("user-1", null)).isFalse();
    }

    @Test
    void start_nullSessionId_isRejected() {
        assertThatThrownBy(() -> ChatSession.start(null, "user-1", "tenant-1", CREATED))
                .isInstanceOf(RuntimeException.class);
    }

    @Test
    void start_nullUserId_isRejected() {
        assertThatThrownBy(() -> ChatSession.start("s-1", null, "tenant-1", CREATED))
                .isInstanceOf(RuntimeException.class);
    }

    @Test
    void start_nullTenantId_isRejected() {
        assertThatThrownBy(() -> ChatSession.start("s-1", "user-1", null, CREATED))
                .isInstanceOf(RuntimeException.class);
    }

    @Test
    void start_nullCreatedAt_isRejected() {
        assertThatThrownBy(() -> ChatSession.start("s-1", "user-1", "tenant-1", null))
                .isInstanceOf(RuntimeException.class);
    }
}
