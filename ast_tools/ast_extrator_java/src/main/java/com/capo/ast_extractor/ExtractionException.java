package com.capo.ast_extractor;

/** A typed extraction failure: the caller reads the code, not the prose. */
public final class ExtractionException extends RuntimeException {

    private final ErrorCode code;

    public ExtractionException(ErrorCode code, String message) {
        super(message);
        this.code = code;
    }

    public ExtractionException(ErrorCode code, String message, Throwable cause) {
        super(message, cause);
        this.code = code;
    }

    public ErrorCode code() {
        return code;
    }
}
