package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.JavaParser;
import com.github.javaparser.ParserConfiguration;

import java.util.ArrayList;
import java.util.List;

/**
 * Everything one weave invocation owns: its parser (with its own configuration), its
 * syntax gate, the "reshaped" flag and the record of which stages modified the AST.
 * Nothing here is shared between invocations, so a failed weave cannot leak state into
 * the next one and concurrent weaves cannot interfere.
 */
public final class WeaveContext {

    private final PayloadParser parser;
    private final WeaveOptions options;
    private final SyntaxGate gate;
    private final List<String> changedStages = new ArrayList<>();
    private final List<String> warnings = new ArrayList<>();
    private boolean reshaped;

    private WeaveContext(WeaveOptions options, SyntaxGate gate) {
        this.options = options;
        this.gate = gate;
        ParserConfiguration configuration = new ParserConfiguration()
            .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE);
        this.parser = new PayloadParser(new JavaParser(configuration));
    }

    public static WeaveContext create() {
        return create(WeaveOptions.NONE);
    }

    public static WeaveContext create(WeaveOptions options) {
        return new WeaveContext(options, new SyntaxGate());
    }

    static WeaveContext create(WeaveOptions options, SyntaxGate gate) {
        return new WeaveContext(options, gate);
    }

    public WeaveOptions options() {
        return options;
    }

    public PayloadParser parser() {
        return parser;
    }

    public SyntaxGate gate() {
        return gate;
    }

    /** A re-declaration replaced a node's children: lexical preservation no longer tracks it. */
    public void markReshaped() {
        reshaped = true;
    }

    public boolean reshaped() {
        return reshaped;
    }

    public void record(String stage, boolean changed) {
        if (changed) {
            changedStages.add(stage);
        }
    }

    /** A non-fatal fact the caller should see (reported in the WeaveResult). */
    public void warn(String warning) {
        if (!warnings.contains(warning)) {
            warnings.add(warning);
        }
    }

    public List<String> warnings() {
        return List.copyOf(warnings);
    }

    public List<String> changedStages() {
        return List.copyOf(changedStages);
    }
}
