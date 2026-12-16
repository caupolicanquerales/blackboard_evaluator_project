package com.blackboard.chatagent.sessionaccess;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class CallerIdentityTest {

    @Test
    void constructorAcceptsNonBlankUserIdAndTenantId() {
        var identity = new CallerIdentity("user123", "tenant456");

        assertThat(identity.userId()).isEqualTo("user123");
        assertThat(identity.tenantId()).isEqualTo("tenant456");
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    void constructorRejectsBlankUserId(String blankUserId) {
        assertThatThrownBy(() -> new CallerIdentity(blankUserId, "tenant456"))
            .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructorRejectsNullUserId() {
        assertThatThrownBy(() -> new CallerIdentity(null, "tenant456"))
            .isInstanceOf(IllegalArgumentException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "   "})
    void constructorRejectsBlankTenantId(String blankTenantId) {
        assertThatThrownBy(() -> new CallerIdentity("user123", blankTenantId))
            .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void constructorRejectsNullTenantId() {
        assertThatThrownBy(() -> new CallerIdentity("user123", null))
            .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void userIdReturnsConstructorValue() {
        var identity = new CallerIdentity("myUser", "myTenant");

        assertThat(identity.userId()).isEqualTo("myUser");
    }

    @Test
    void tenantIdReturnsConstructorValue() {
        var identity = new CallerIdentity("myUser", "myTenant");

        assertThat(identity.tenantId()).isEqualTo("myTenant");
    }
}
