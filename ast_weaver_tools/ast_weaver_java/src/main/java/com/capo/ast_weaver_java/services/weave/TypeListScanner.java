package com.capo.ast_weaver_java.services.weave;

import java.util.ArrayList;
import java.util.List;

/**
 * Splits a comma-separated type list at its top-level commas. Generic depth ({@code <>})
 * counts only outside parentheses, string and char literals; {@code ->} is not a closing
 * bracket. Last-resort only: lists of reference types are split by the Java grammar itself.
 */
final class TypeListScanner {

    private TypeListScanner() {
    }

    static List<String> split(String text) {
        List<String> parts = new ArrayList<>();
        int generics = 0;
        int parens = 0;
        int brackets = 0;
        int start = 0;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '"' || c == '\'') {
                i = endOfLiteral(text, i);
            } else if (c == '(') {
                parens++;
            } else if (c == ')') {
                parens--;
            } else if (parens == 0 && c == '[') {
                brackets++;
            } else if (parens == 0 && c == ']') {
                brackets--;
            } else if (parens == 0 && c == '<') {
                generics++;
            } else if (parens == 0 && c == '>' && !(i > 0 && text.charAt(i - 1) == '-')) {
                generics--;
            } else if (c == ',' && parens == 0 && generics == 0 && brackets == 0) {
                parts.add(text.substring(start, i).trim());
                start = i + 1;
            }
        }
        parts.add(text.substring(start).trim());
        return parts;
    }

    private static int endOfLiteral(String text, int open) {
        char quote = text.charAt(open);
        for (int i = open + 1; i < text.length(); i++) {
            if (text.charAt(i) == '\\') {
                i++;
            } else if (text.charAt(i) == quote) {
                return i;
            }
        }
        return text.length() - 1;
    }
}
