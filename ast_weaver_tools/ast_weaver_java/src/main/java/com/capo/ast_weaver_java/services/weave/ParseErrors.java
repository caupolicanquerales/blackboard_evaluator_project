package com.capo.ast_weaver_java.services.weave;

/**
 * Formats grammar failures into the payload-facing messages the retry loop reads:
 * the compiler's first line, and a bounded preview of the offending fragment.
 */
public final class ParseErrors {

    private static final int HEAD_LIMIT = 80;
    private static final int SUMMARY_LINES = 3;

    private ParseErrors() {
    }

    /** Up to {@value #SUMMARY_LINES} non-blank diagnostic lines, each kept whole (never cut mid-line). */
    public static String summary(String message) {
        if (message == null || message.isBlank()) {
            return "unknown parse problem";
        }
        return message.lines().map(String::trim).filter(line -> !line.isEmpty()).limit(SUMMARY_LINES)
            .collect(java.util.stream.Collectors.joining(" / "));
    }

    public static String head(String text) {
        String line = text.strip().lines().findFirst().orElse("");
        return line.length() <= HEAD_LIMIT ? line : line.substring(0, HEAD_LIMIT) + "...";
    }
}
