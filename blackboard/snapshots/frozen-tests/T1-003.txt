package com.blackboard.chatagent.shared;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import reactor.core.publisher.Mono;
import reactor.test.StepVerifier;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.*;

@ExtendWith(MockitoExtension.class)
class AuditPortTest {

	private List<AuditEntry> recordedEntries;

	@Test
	void recordCompleteEmptyAndStoresEntryOnce() {
		recordedEntries = new ArrayList<>();
		AuditPort port = entry -> {
			recordedEntries.add(entry);
			return Mono.empty();
		};

		AuditEntry entry = new AuditEntry("actor", "action", "outcome", Instant.now(), "correlation-123");

		StepVerifier.create(port.record(entry))
			.verifyComplete();

		assertThat(recordedEntries).hasSize(1).containsExactly(entry);
	}

	@Test
	void recordWithNullEntryThrowsNullPointerException() {
		recordedEntries = new ArrayList<>();
		AuditPort port = entry -> {
			recordedEntries.add(entry);
			return Mono.empty();
		};

		assertThatThrownBy(() -> port.record(null).block())
			.isInstanceOf(NullPointerException.class);

		assertThat(recordedEntries).hasSize(0);
	}
}
