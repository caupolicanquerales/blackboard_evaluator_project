package com.blackboard.chatagent.sessionaccess;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.HashSet;
import java.util.Set;
import org.junit.jupiter.api.Test;

class OpaqueSessionIdGeneratorTest {

    private static final int SAMPLE_SIZE = 1000;

    @Test
    void next_returnsNonBlankId() {
        OpaqueSessionIdGenerator generator = new OpaqueSessionIdGenerator();

        String id = generator.next();

        assertThat(id).isNotNull().isNotBlank();
    }

    @Test
    void next_successiveCalls_areUnique() {
        OpaqueSessionIdGenerator generator = new OpaqueSessionIdGenerator();
        Set<String> ids = new HashSet<>();

        for (int i = 0; i < SAMPLE_SIZE; i++) {
            ids.add(generator.next());
        }

        assertThat(ids).hasSize(SAMPLE_SIZE);
    }

    @Test
    void next_differentGeneratorInstances_produceDistinctIds() {
        String first = new OpaqueSessionIdGenerator().next();
        String second = new OpaqueSessionIdGenerator().next();

        assertThat(first).isNotEqualTo(second);
    }

    @Test
    void next_ids_areNotSequentialCounters() {
        OpaqueSessionIdGenerator generator = new OpaqueSessionIdGenerator();

        String first = generator.next();
        String second = generator.next();

        assertThat(first).doesNotMatch("\\d{1,18}");
        assertThat(second).doesNotMatch("\\d{1,18}");
    }

    @Test
    void next_ids_carryNoUserOrTenantText() {
        OpaqueSessionIdGenerator generator = new OpaqueSessionIdGenerator();

        for (int i = 0; i < 100; i++) {
            assertThat(generator.next().toLowerCase())
                    .doesNotContain("user", "tenant", "@", "tenant-", "user-");
        }
    }

    @Test
    void next_ids_haveNoStructuredPrefixDerivedFromKeys() {
        OpaqueSessionIdGenerator generator = new OpaqueSessionIdGenerator();

        String id = generator.next();

        assertThat(id).matches("[A-Za-z0-9_-]{16,}");
    }
}
