package com.capo.ast_extractor;

/** Failure classes of the extractor and the process exit code each one maps to. */
public enum ErrorCode {
    USAGE_ERROR(1),
    TARGET_NOT_FOUND(2),
    METHOD_NOT_FOUND(3),
    SOURCE_UNPARSEABLE(4),
    IO_ERROR(6),
    INTERNAL_ERROR(1);

    private final int exitCode;

    ErrorCode(int exitCode) {
        this.exitCode = exitCode;
    }

    public int exitCode() {
        return exitCode;
    }
}
