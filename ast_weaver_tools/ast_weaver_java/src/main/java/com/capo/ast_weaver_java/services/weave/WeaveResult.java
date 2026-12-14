package com.capo.ast_weaver_java.services.weave;

import java.util.List;

/**
 * The machine-readable outcome of one weave, printed as a single JSON object on stdout.
 * {@code status}: {@code applied} (file written), {@code no_op} (idempotent: rendered
 * source already identical), {@code error}. {@code changed} is the ground truth - whether
 * the bytes on disk differ - while diagnostics name the stages that modified the AST and
 * warnings flag non-fatal facts (e.g. the file was re-printed without lexical preservation).
 */
public record WeaveResult(String status, boolean changed, String errorCode,
        List<String> diagnostics, String targetFile, List<String> warnings, String category) {

    public WeaveResult {
        diagnostics = diagnostics == null ? List.of() : List.copyOf(diagnostics);
        warnings = warnings == null ? List.of() : List.copyOf(warnings);
    }

    public static WeaveResult applied(String targetFile, List<String> diagnostics, List<String> warnings) {
        return new WeaveResult("applied", true, null, diagnostics, targetFile, warnings, null);
    }

    public static WeaveResult noOp(String targetFile, List<String> diagnostics, List<String> warnings) {
        return new WeaveResult("no_op", false, null, diagnostics, targetFile, warnings, null);
    }

    /** {@code category}: payload | target | semantic | environment | internal - who answers for the failure. */
    public static WeaveResult failed(ErrorCode code, String category, String targetFile, List<String> diagnostics) {
        return new WeaveResult("error", false, code.name(), diagnostics, targetFile, List.of(), category);
    }

    public int exitCode() {
        return switch (status) {
            case "applied" -> 0;
            case "no_op" -> 2;
            default -> ErrorCode.valueOf(errorCode).exitCode();
        };
    }
}
