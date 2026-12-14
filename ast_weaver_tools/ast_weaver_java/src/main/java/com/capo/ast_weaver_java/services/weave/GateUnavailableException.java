package com.capo.ast_weaver_java.services.weave;

import java.util.List;

/**
 * The syntax gate could not render a verdict (no JDK compiler, or an internal compiler
 * failure). Distinct from a payload problem: the environment must be fixed, and nothing
 * unvalidated is ever written.
 */
public final class GateUnavailableException extends WeaveException {

    public GateUnavailableException(String message, Throwable cause) {
        super(ErrorCode.GATE_FAILED, message, List.of(), ENVIRONMENT, cause);
    }
}
