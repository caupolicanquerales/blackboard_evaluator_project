package com.blackboard.chatagent.sessionaccess;

import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;
import reactor.test.StepVerifier;

class SessionStartRateLimiterTest {

    private static final int LIMIT_PER_MINUTE = 2;

    private static final class MutableClock extends Clock {
        private Instant now = Instant.parse("2026-01-01T00:00:00Z");

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }

    private SessionStartRateLimiter limiter(Clock clock) {
        return new SessionStartRateLimiter(LIMIT_PER_MINUTE, clock);
    }

    @Test
    void tryAcquire_firstTwoCallsWithinLimit_emitTrue() {
        SessionStartRateLimiter limiter = limiter(new MutableClock());

        StepVerifier.create(limiter.tryAcquire("user-1")).expectNext(true).verifyComplete();
        StepVerifier.create(limiter.tryAcquire("user-1")).expectNext(true).verifyComplete();
    }

    @Test
    void tryAcquire_thirdCallWithinSameMinute_emitsFalse() {
        SessionStartRateLimiter limiter = limiter(new MutableClock());
        limiter.tryAcquire("user-1").block();
        limiter.tryAcquire("user-1").block();

        StepVerifier.create(limiter.tryAcquire("user-1")).expectNext(false).verifyComplete();
    }

    @Test
    void tryAcquire_differentUserAfterLimitExhausted_emitsTrue() {
        SessionStartRateLimiter limiter = limiter(new MutableClock());
        limiter.tryAcquire("user-1").block();
        limiter.tryAcquire("user-1").block();
        limiter.tryAcquire("user-1").block();

        StepVerifier.create(limiter.tryAcquire("user-2")).expectNext(true).verifyComplete();
    }

    @Test
    void tryAcquire_afterWindowElapsed_emitsTrueAgain() {
        MutableClock clock = new MutableClock();
        SessionStartRateLimiter limiter = limiter(clock);
        limiter.tryAcquire("user-1").block();
        limiter.tryAcquire("user-1").block();
        clock.now = clock.now.plusSeconds(61);

        StepVerifier.create(limiter.tryAcquire("user-1")).expectNext(true).verifyComplete();
    }

    @Test
    void tryAcquire_nullUserId_rejected() {
        SessionStartRateLimiter limiter = limiter(new MutableClock());

        assertThatThrownBy(() -> limiter.tryAcquire(null).block())
                .isInstanceOf(NullPointerException.class);
    }
}
