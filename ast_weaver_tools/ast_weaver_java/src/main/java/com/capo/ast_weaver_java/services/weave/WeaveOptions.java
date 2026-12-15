package com.capo.ast_weaver_java.services.weave;

/**
 * Per-invocation switches. {@code classpath} turns on the semantic gate (javac attribution
 * of the rendered file against that classpath, nothing emitted); {@code semanticWarnOnly}
 * reports its findings as warnings instead of refusing the write - useful in a TDD flow
 * where sibling units do not exist yet. {@code policy} carries the project conventions and
 * {@code environment} what the weaver touches outside the target (locks, corpus, release level).
 */
public record WeaveOptions(String classpath, boolean semanticWarnOnly, WeavePolicy policy,
        Environment environment) {

    public static final WeaveOptions NONE = new WeaveOptions(null, false);

    public WeaveOptions {
        policy = policy == null ? WeavePolicy.DEFAULT : policy;
        environment = environment == null ? Environment.DEFAULT : environment;
    }

    public WeaveOptions(String classpath, boolean semanticWarnOnly, WeavePolicy policy) {
        this(classpath, semanticWarnOnly, policy, Environment.DEFAULT);
    }

    public WeaveOptions(String classpath, boolean semanticWarnOnly) {
        this(classpath, semanticWarnOnly, WeavePolicy.DEFAULT);
    }

    public boolean semanticGateEnabled() {
        return classpath != null;
    }
}
