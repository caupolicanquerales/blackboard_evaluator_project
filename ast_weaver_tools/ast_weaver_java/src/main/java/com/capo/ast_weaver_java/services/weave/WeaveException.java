package com.capo.ast_weaver_java.services.weave;

import java.util.List;

/** A weave failure that carries its {@link ErrorCode} and its routing category; the retry loop reads those, not the prose. */
public class WeaveException extends IllegalArgumentException {

    /** Whose fault the failure is, so a caller can decide who answers for it. */
    public static final String PAYLOAD = "payload";
    public static final String TARGET = "target";
    public static final String SEMANTIC = "semantic";
    public static final String ENVIRONMENT = "environment";
    public static final String INTERNAL = "internal";

    private final ErrorCode code;
    private final List<String> diagnostics;
    private final String category;
    private String hint;

    public WeaveException(ErrorCode code, String message) {
        this(code, message, List.of(), null, null);
    }

    public WeaveException(ErrorCode code, String message, Throwable cause) {
        this(code, message, List.of(), null, cause);
    }

    /** {@code diagnostics}: the individual findings (one per compiler message) for the JSON result. */
    public WeaveException(ErrorCode code, String message, List<String> diagnostics, Throwable cause) {
        this(code, message, diagnostics, null, cause);
    }

    public WeaveException(ErrorCode code, String message, List<String> diagnostics, String category,
            Throwable cause) {
        super(message, cause);
        this.code = code;
        this.diagnostics = List.copyOf(diagnostics);
        this.category = category;
    }

    /** Attaches the closest legal form of what was rejected; returns this for throw-chaining. */
    public WeaveException withHint(String repairHint) {
        this.hint = repairHint;
        return this;
    }

    public String hint() {
        return hint;
    }

    public ErrorCode code() {
        return code;
    }

    public List<String> diagnostics() {
        return diagnostics;
    }

    /** Explicit category when the thrower knows it, else the code's default. */
    public String category() {
        return category != null ? category : categoryOf(code);
    }

    public static String categoryOf(ErrorCode code) {
        return switch (code) {
            case PAYLOAD_INVALID, GATE_FAILED -> PAYLOAD;
            case TARGET_UNPARSEABLE -> TARGET;
            case IO_ERROR, USAGE_ERROR -> ENVIRONMENT;
            case INTERNAL_ERROR -> INTERNAL;
        };
    }
}
