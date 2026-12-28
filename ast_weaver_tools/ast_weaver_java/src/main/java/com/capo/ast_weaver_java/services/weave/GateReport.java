package com.capo.ast_weaver_java.services.weave;

import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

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
 *   <li>{@link Category#SEMANTIC} - an attribution error whose verdict depends on the classpath or on
 *       other declarations (types, arity, abstract methods not implemented, ...).</li>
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

        /**
         * The finding without its position and volatile details: lines shift and javac's
         * required/found/reason prose changes while a weave edits the file; the code, the headline
         * and the symbol do not.
         */
        public String identity() {
            Matcher details = DETAILS.matcher(message);
            if (!details.find()) {
                return code + ": " + message;
            }
            Matcher symbol = SYMBOL_DETAIL.matcher(message);
            return code + ": " + message.substring(0, details.start())
                + (symbol.find() ? " (" + symbol.group() + ")" : "");
        }
    }

    private static final Pattern DETAILS = Pattern.compile(" \\((?:symbol|required|found|reason):");

    private static final Pattern SYMBOL_DETAIL = Pattern.compile("symbol:.*?(?=; |\\)$)");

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
