package com.capo.ast_weaver_java.services.weave;

/**
 * Per-invocation switches. {@code classpath} turns on the semantic gate (javac attribution
 * of the rendered file against that classpath, nothing emitted); {@code semanticWarnOnly}
 * reports its findings as warnings instead of refusing the write - useful in a TDD flow
 * where sibling units do not exist yet.
 */
public record WeaveOptions(String classpath, boolean semanticWarnOnly) {

    public static final WeaveOptions NONE = new WeaveOptions(null, false);

    public boolean semanticGateEnabled() {
        return classpath != null;
    }
}
