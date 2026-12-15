package com.capo.ast_weaver_java.services.weave;

import java.util.List;

/**
 * The verdict of ONE {@code javac} run over a rendered file: every error, classified once by
 * its compiler code and reduced to one concise line.
 *
 * <ul>
 *   <li>{@link Category#SYNTAX} - the parser rejected the file (nothing else is attributed).</li>
 *   <li>{@link Category#STRUCTURAL} - holds without any classpath: duplicates, erasure clashes,
 *       illegal modifiers, bodies vs abstractness, public type vs file name, final reassignment.</li>
 *   <li>{@link Category#UNRESOLVED} - a symbol/package javac cannot find ({@code cant.resolve*},
 *       {@code doesnt.exist}): an error only if a classpath was supplied.</li>
 *   <li>{@link Category#SEMANTIC} - every other attribution error (types, arity, abstract
 *       methods not implemented, ...).</li>
 * </ul>
 */
public record GateReport(List<Finding> findings) {

    public enum Category { SYNTAX, STRUCTURAL, UNRESOLVED, SEMANTIC }

    /** One compiler diagnostic. {@code code} is javac's key without the {@code compiler.err.} prefix. */
    public record Finding(Category category, String code, long line, String message) {

        /** {@code line 3 [already.defined]: variable a is already defined in class F}. */
        public String render() {
            return "line " + line + " [" + code + "]: " + message;
        }

        /** The finding without its position: lines shift while a weave edits the file, the rest does not. */
        public String identity() {
            return code + ": " + message;
        }
    }

    public GateReport {
        findings = List.copyOf(findings);
    }

    public List<Finding> of(Category category) {
        return findings.stream().filter(finding -> finding.category() == category).toList();
    }

    public boolean hasSyntaxErrors() {
        return findings.stream().anyMatch(finding -> finding.category() == Category.SYNTAX);
    }

    public static List<String> render(List<Finding> findings) {
        return findings.stream().map(Finding::render).toList();
    }
}
