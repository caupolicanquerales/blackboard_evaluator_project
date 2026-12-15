package com.capo.ast_weaver_java.services.weave;

/** A fault in what the coder sent (malformed, ambiguous or contradictory payload): {@code PAYLOAD_INVALID}. */
public final class PayloadException extends WeaveException {

    public PayloadException(String message) {
        super(ErrorCode.PAYLOAD_INVALID, message);
    }

    public PayloadException(String message, Throwable cause) {
        super(ErrorCode.PAYLOAD_INVALID, message, cause);
    }
}
