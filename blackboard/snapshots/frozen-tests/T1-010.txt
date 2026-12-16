package com.blackboard.chatagent.shared;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.function.Function;
import org.junit.jupiter.api.Test;

class ProgressEventTest {

    @Test
    void text_givenText_yieldsTextKindWithText() {
        ProgressEvent event = ProgressEvent.text("hello");

        assertThat(event.kind().name()).isEqualTo("TEXT");
        assertThat(event.text()).isEqualTo("hello");
    }

    @Test
    void toolStep_givenName_yieldsToolStepKindWithText() {
        ProgressEvent event = ProgressEvent.toolStep("search");

        assertThat(event.kind().name()).isEqualTo("TOOL_STEP");
        assertThat(event.text()).isEqualTo("search");
    }

    @Test
    void limitNotice_givenText_yieldsLimitNoticeKindWithText() {
        ProgressEvent event = ProgressEvent.limitNotice("limit reached");

        assertThat(event.kind().name()).isEqualTo("LIMIT_NOTICE");
        assertThat(event.text()).isEqualTo("limit reached");
    }

    @Test
    void complete_noArgs_yieldsCompleteKindWithEmptyText() {
        ProgressEvent event = ProgressEvent.complete();

        assertThat(event.kind().name()).isEqualTo("COMPLETE");
        assertThat(event.text()).isEmpty();
    }

    @Test
    void text_nullText_isRejected() {
        assertRejectsNull(ProgressEvent::text);
    }

    @Test
    void toolStep_nullText_isRejected() {
        assertRejectsNull(ProgressEvent::toolStep);
    }

    @Test
    void limitNotice_nullText_isRejected() {
        assertRejectsNull(ProgressEvent::limitNotice);
    }

    private static void assertRejectsNull(Function<String, ProgressEvent> factory) {
        assertThatThrownBy(() -> factory.apply(null)).isInstanceOf(NullPointerException.class);
    }
}
