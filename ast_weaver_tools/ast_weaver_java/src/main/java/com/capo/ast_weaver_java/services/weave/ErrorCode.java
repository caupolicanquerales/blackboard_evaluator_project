package com.capo.ast_weaver_java.services.weave;

/** Failure classes of the weaver and the process exit code each one maps to. */
public enum ErrorCode {
    USAGE_ERROR(1),
    INTERNAL_ERROR(1),
    PAYLOAD_INVALID(3),
    TARGET_UNPARSEABLE(4),
    GATE_FAILED(5),
    IO_ERROR(6);

    private final int exitCode;

    ErrorCode(int exitCode) {
        this.exitCode = exitCode;
    }

    public int exitCode() {
        return exitCode;
    }
}
