package com.blackboard.chatagent.sessionaccess;

import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;
import reactor.core.publisher.Mono;
import reactor.test.StepVerifier;

import java.time.Instant;

class JwtCallerIdentityAdapterTest {

    private final JwtCallerIdentityAdapter adapter = new JwtCallerIdentityAdapter();

    @Test
    void resolve_nullJwt_emitsError() {
        StepVerifier.create(Mono.defer(() -> adapter.resolve(null)))
                .expectError()
                .verify();
    }

    @Test
    void resolve_jwtWithoutSubjectOrTenantClaims_emitsError() {
        Jwt jwt = tokenWithClaims(builder -> { });

        StepVerifier.create(Mono.defer(() -> adapter.resolve(jwt)))
                .expectError()
                .verify();
    }

    @Test
    void resolve_subjectWithoutTenantClaim_emitsError() {
        Jwt jwt = tokenWithClaims(builder -> builder.subject("user-123"));

        StepVerifier.create(Mono.defer(() -> adapter.resolve(jwt)))
                .expectError()
                .verify();
    }

    private static Jwt tokenWithClaims(java.util.function.Consumer<Jwt.Builder> claims) {
        Jwt.Builder builder = Jwt.withTokenValue("opaque-test-token")
                .header("alg", "RS256")
                .issuedAt(Instant.parse("2026-01-01T00:00:00Z"))
                .expiresAt(Instant.parse("2026-01-01T01:00:00Z"));
        claims.accept(builder);
        return builder.build();
    }
}
