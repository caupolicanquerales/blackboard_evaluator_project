package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.comments.Comment;
import com.github.javaparser.ast.DataKey;

import java.util.Optional;

/**
 * The exact text a payload fragment was written as. A fragment parsed from payload text knows
 * its source and range, so what it contributes to the file can be emitted VERBATIM (comments,
 * trailing comments and layout intact) instead of being re-printed by the pretty printer, which
 * re-lays out statements and moves trailing comments. The recorded text is only trusted while
 * the node still prints the way it did when it was recorded (a fixup may have changed it).
 */
final class PayloadText {

    /** @param text the fragment as written; @param printed what the node printed as when recorded */
    record Verbatim(String text, String printed) {
    }

    private static final DataKey<Verbatim> KEY = new DataKey<>() { };

    private PayloadText() {
    }

    /** Records the text of {@code node} (and of its body, for callables) from the source it was parsed from. */
    static void attach(String source, BodyDeclaration<?> node) {
        LineIndex lines = new LineIndex(source);
        record(source, lines, node, true);
        if (node instanceof MethodDeclaration method) {
            method.getBody().ifPresent(body -> record(source, lines, body, false));
        } else if (node instanceof ConstructorDeclaration constructor) {
            record(source, lines, constructor.getBody(), false);
        } else if (node instanceof CompactConstructorDeclaration compact) {
            record(source, lines, compact.getBody(), false);
        }
    }

    private static void record(String source, LineIndex lines, Node node, boolean withTrailingComment) {
        if (node.getRange().isEmpty()) {
            return;
        }
        int start = lines.startOffset(node.getRange().get());
        int end = lines.endOffset(node.getRange().get());
        Optional<Comment> comment = node.getComment();
        if (comment.isPresent() && comment.get().getRange().isPresent()) {
            start = Math.min(start, lines.startOffset(comment.get().getRange().get()));
        }
        if (withTrailingComment) {
            end = endOfTrailingLineComment(source, end);
        }
        if (start < 0 || end > source.length() || start >= end) {
            return;
        }
        node.setData(KEY, new Verbatim(source.substring(start, end), node.toString()));
    }

    /** A {@code // comment} on the same line after a member belongs to it: extends {@code end} over it. */
    static int endOfTrailingLineComment(String source, int end) {
        int cursor = end;
        while (cursor < source.length() && (source.charAt(cursor) == ' ' || source.charAt(cursor) == '\t')) {
            cursor++;
        }
        if (source.startsWith("//", cursor)) {
            int lineEnd = source.indexOf('\n', cursor);
            int stop = lineEnd < 0 ? source.length() : lineEnd;
            return source.charAt(stop - 1 < 0 ? 0 : stop - 1) == '\r' ? stop - 1 : stop;
        }
        if (source.startsWith("/*", cursor)) {
            // D5: a block comment that closes on the same line belongs to the member just as a line comment does
            int close = source.indexOf("*/", cursor + 2);
            int lineEnd = source.indexOf('\n', cursor);
            if (close >= 0 && (lineEnd < 0 || close < lineEnd)) {
                return close + 2;
            }
        }
        return end;
    }

    /** The recorded text, only when the node still prints exactly as it did when recorded. */
    static Optional<String> unchanged(Node node) {
        Verbatim recorded = node.containsData(KEY) ? node.getData(KEY) : null;
        return recorded != null && recorded.printed().equals(node.toString())
            ? Optional.of(recorded.text()) : Optional.empty();
    }

    static boolean carries(Node node) {
        return node.containsData(KEY);
    }
}
