package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.JavaParser;
import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.ast.Node;

import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Everything one weave invocation owns: its parser (with its own configuration), its
 * syntax gate, the loaded file's snapshot and the record of which stages modified the AST.
 * Nothing here is shared between invocations, so a failed weave cannot leak state into
 * the next one and concurrent weaves cannot interfere.
 */
public final class WeaveContext {

    private final PayloadParser parser;
    private final WeaveOptions options;
    private final SyntaxGate gate;
    private final List<String> changedStages = new ArrayList<>();
    private final List<String> warnings = new ArrayList<>();
    private final List<String> memberOutcomes = new ArrayList<>();
    private final List<String> appliedFixups = new ArrayList<>();
    private String originalSource;
    private FileSnapshot snapshot;

    private WeaveContext(WeaveOptions options, SyntaxGate gate) {
        this.options = options;
        this.gate = gate;
        ParserConfiguration configuration = new ParserConfiguration()
            .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE);
        this.parser = new PayloadParser(new JavaParser(configuration), options.policy());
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

    /** The target file as loaded (before any edit): the baseline the gates compare the woven result with. */
    public void rememberOriginal(String source) {
        this.originalSource = source;
    }

    public java.util.Optional<String> originalSource() {
        return java.util.Optional.ofNullable(originalSource);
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

    /** The loaded file's layout, kept so an edited file can be rendered by range ({@link RangeRenderer}). */
    void rememberSnapshot(FileSnapshot loaded) {
        this.snapshot = loaded;
    }

    Optional<FileSnapshot> snapshot() {
        return Optional.ofNullable(snapshot);
    }

    /** A node-local identifier rewrite (RENAME): the original-source range of the name and its new text (N12). */
    public record NameEdit(int start, int end, String text) {
    }

    private final Map<Node, NameEdit> nameEdits = new IdentityHashMap<>();

    void recordNameEdit(Node node, int start, int end, String text) {
        nameEdits.put(node, new NameEdit(start, end, text));
    }

    Map<Node, NameEdit> nameEdits() {
        return nameEdits;
    }

    private boolean wholeFileReprint;

    void markWholeFileReprint() {
        wholeFileReprint = true;
    }

    public boolean wholeFileReprint() {
        return wholeFileReprint;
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

    /** The per-fragment accounting of {@link MemberWeaver}: {@code added|replaced|unchanged <key>}. */
    public List<String> memberOutcomes() {
        return memberOutcomes;
    }

    /** The JLS fixups applied to the woven AST ({@code SemanticFixups}), one line per change. */
    public List<String> appliedFixups() {
        return appliedFixups;
    }

    public List<String> changedStages() {
        return List.copyOf(changedStages);
    }
}
