package com.blackboard.chatagent.sessionaccess;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import reactor.core.publisher.Mono;
import reactor.test.StepVerifier;

class ChatSessionStoreTest {

    private ChatSessionStore store;

    @BeforeEach
    void setUp() {
        store = new FakeChatSessionStore();
    }

    @Test
    void save_storesSession() {
        ChatSession session = ChatSession.start("sid-1", "user-1", "tenant-1", Instant.now());

        StepVerifier.create(store.save(session)).expectNext(session).verifyComplete();
    }

    @Test
    void byIdAndTenant_returnsSavedSession() {
        ChatSession session = ChatSession.start("sid-1", "user-1", "tenant-1", Instant.now());
        store.save(session).block();

        StepVerifier.create(store.byIdAndTenant("sid-1", "tenant-1"))
                .expectNext(session)
                .verifyComplete();
    }

    @Test
    void byIdAndTenant_differentTenant_yieldsEmpty() {
        ChatSession session = ChatSession.start("sid-1", "user-1", "tenant-1", Instant.now());
        store.save(session).block();

        StepVerifier.create(store.byIdAndTenant("sid-1", "tenant-2")).verifyComplete();
    }

    @Test
    void byIdAndTenant_unknownSessionId_yieldsEmpty() {
        ChatSession session = ChatSession.start("sid-1", "user-1", "tenant-1", Instant.now());
        store.save(session).block();

        StepVerifier.create(store.byIdAndTenant("sid-unknown", "tenant-1")).verifyComplete();
    }

    @Test
    void save_nullSession_fails() {
        StepVerifier.create(store.save(null)).verifyError(IllegalArgumentException.class);
    }

    static class FakeChatSessionStore implements ChatSessionStore {
        private final Map<String, ChatSession> sessions = new HashMap<>();

        @Override
        public Mono<ChatSession> save(ChatSession session) {
            if (session == null) {
                return Mono.error(new IllegalArgumentException("session must not be null"));
            }
            sessions.put(session.sessionId(), session);
            return Mono.just(session);
        }

        @Override
        public Mono<ChatSession> byIdAndTenant(String sessionId, String tenantId) {
            ChatSession session = sessions.get(sessionId);
            if (session != null && tenantId.equals(session.tenantId())) {
                return Mono.just(session);
            }
            return Mono.empty();
        }
    }
}
