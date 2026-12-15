package com.capo.ast_weaver_java.services.weave;

import java.util.HashSet;
import java.util.Set;

/**
 * Finds the lines of a Java source fragment that begin INSIDE a text block ({@code """ ... """}).
 * Their leading whitespace is part of the literal's value (the closing delimiter's indentation sets
 * the stripping), so re-indenting them changes the string the program holds. Layout code consults
 * this to leave those lines byte-identical (D2, D3).
 */
final class TextBlocks {

    private static final String DELIMITER = "\"\"\"";

    private TextBlocks() {
    }

    /** Zero-based indexes of the lines that start inside a text block (the closing delimiter line included). */
    static Set<Integer> protectedLines(String text) {
        Set<Integer> protectedLines = new HashSet<>();
        boolean inBlock = false;
        int line = 0;
        int i = 0;
        int n = text.length();
        while (i < n) {
            char c = text.charAt(i);
            if (c == '\n') {
                line++;
                if (inBlock) {
                    protectedLines.add(line);
                }
                i++;
            } else if (inBlock) {
                if (c == '\\') {
                    if (i + 1 < n && text.charAt(i + 1) == '\n') {
                        line++;
                        protectedLines.add(line);
                    }
                    i += 2;
                } else if (text.startsWith(DELIMITER, i)) {
                    inBlock = false;
                    i += DELIMITER.length();
                } else {
                    i++;
                }
            } else if (text.startsWith(DELIMITER, i)) {
                inBlock = true;
                i += DELIMITER.length();
            } else if (c == '"' || c == '\'') {
                i = endOfLiteral(text, i);
            } else if (text.startsWith("//", i)) {
                int newline = text.indexOf('\n', i);
                i = newline < 0 ? n : newline;
            } else if (text.startsWith("/*", i)) {
                int close = text.indexOf("*/", i + 2);
                int stop = close < 0 ? n : close + 2;
                for (int k = i; k < stop; k++) {
                    if (text.charAt(k) == '\n') {
                        line++;
                    }
                }
                i = stop;
            } else {
                i++;
            }
        }
        return protectedLines;
    }

    /** The index just past a single-line string or char literal starting at {@code open}; stops before a newline. */
    private static int endOfLiteral(String text, int open) {
        char quote = text.charAt(open);
        int j = open + 1;
        while (j < text.length()) {
            char c = text.charAt(j);
            if (c == '\\') {
                j += 2;
            } else if (c == quote) {
                return j + 1;
            } else if (c == '\n') {
                return j;
            } else {
                j++;
            }
        }
        return text.length();
    }
}
