package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;
import reactor.test.StepVerifier;

class CorrelationWebFilterTest {

    private static final String HEADER = "X-Request-Id";
    private static final String KEY = "requestId";

    private final CorrelationWebFilter filter = new CorrelationWebFilter();

    private MockServerWebExchange exchange(String inboundId) {
        MockServerHttpRequest.BaseBuilder<?> builder = MockServerHttpRequest.get("/any");
        if (inboundId != null) {
            builder.header(HEADER, inboundId);
        }
        return MockServerWebExchange.from(builder);
    }

    private String run(MockServerWebExchange exchange, AtomicReference<Object> ctxValue) {
        WebFilterChain chain = ex -> Mono.deferContextual(ctx -> {
            ctxValue.set(ctx.getOrDefault(KEY, null));
            return Mono.empty();
        });
        StepVerifier.create(filter.filter(exchange, chain)).verifyComplete();
        return exchange.getResponse().getHeaders().getFirst(HEADER);
    }

    @Test
    void filter_inboundRequestId_isAdoptedEverywhere() {
        MockServerWebExchange exchange = exchange("abc-123");
        AtomicReference<Object> ctx = new AtomicReference<>();

        String echoed = run(exchange, ctx);

        assertThat(echoed).isEqualTo("abc-123");
        assertThat((Object) exchange.getAttribute(KEY)).isEqualTo("abc-123");
        assertThat(ctx.get()).isEqualTo("abc-123");
    }

    @Test
    void filter_absentRequestId_isGeneratedAndPropagated() {
        MockServerWebExchange exchange = exchange(null);
        AtomicReference<Object> ctx = new AtomicReference<>();

        String echoed = run(exchange, ctx);

        assertThat(echoed).isNotBlank();
        assertThat((Object) exchange.getAttribute(KEY)).isEqualTo(echoed);
        assertThat(ctx.get()).isEqualTo(echoed);
    }

    @Test
    void filter_absentRequestIdTwice_generatesUniqueIds() {
        String first = run(exchange(null), new AtomicReference<>());
        String second = run(exchange(null), new AtomicReference<>());

        assertThat(first).isNotBlank().isNotEqualTo(second);
    }
}
