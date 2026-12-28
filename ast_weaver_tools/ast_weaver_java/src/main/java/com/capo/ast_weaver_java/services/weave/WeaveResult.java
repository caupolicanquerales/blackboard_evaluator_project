package com.capo.ast_weaver_java.services.weave;

import java.util.List;

/**
 * The machine-readable outcome of one weave, printed as a single JSON object on stdout.
 * {@code status}: {@code applied} (file written), {@code no_op} (idempotent: rendered
 * source already identical), {@code error}. {@code changed} is the ground truth - whether
 * the bytes on disk differ - while diagnostics name the stages that modified the AST and
 * warnings flag non-fatal facts (e.g. the whole file had to be re-printed instead of edited by range).
 */
public record WeaveResult(String status, boolean changed, String errorCode,
        List<String> diagnostics, String targetFile, List<String> warnings, String category,
        List<String> changedMembers, List<String> hints, List<String> appliedFixups, boolean wholeFileReprint) {

    public WeaveResult(String status, boolean changed, String errorCode, List<String> diagnostics,
            String targetFile, List<String> warnings, String category) {
        this(status, changed, errorCode, diagnostics, targetFile, warnings, category, List.of(), List.of(), List.of(),
            false);
    }

    public WeaveResult {
        changedMembers = changedMembers == null ? List.of() : List.copyOf(changedMembers);
        hints = hints == null ? List.of() : List.copyOf(hints);
        appliedFixups = appliedFixups == null ? List.of() : List.copyOf(appliedFixups);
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

    /** The same result naming the file it concerns (failures know it only once the path has been resolved). */
    public WeaveResult withTargetFile(String file) {
        return new WeaveResult(status, changed, errorCode, diagnostics, file, warnings, category, changedMembers,
            hints, appliedFixups, wholeFileReprint);
    }

    /** Set when the file was re-printed whole, so formatting churn is never only a warning string. */
    public WeaveResult withWholeFileReprint(boolean reprinted) {
        return new WeaveResult(status, changed, errorCode, diagnostics, targetFile, warnings, category,
            changedMembers, hints, appliedFixups, reprinted);
    }

    /** Per-fragment accounting: {@code added|replaced|unchanged <identity>}. */
    public WeaveResult withChangedMembers(List<String> members) {
        return new WeaveResult(status, changed, errorCode, diagnostics, targetFile, warnings, category,
            members, hints, appliedFixups, wholeFileReprint);
    }

    /** The JLS rules the weaver applied on its own ({@code [JLS 9.4.3] Api.size(): added 'default' …}). */
    public WeaveResult withAppliedFixups(List<String> fixups) {
        return new WeaveResult(status, changed, errorCode, diagnostics, targetFile, warnings, category,
            changedMembers, hints, fixups, wholeFileReprint);
    }

    /** Repair hints for the coder: the closest legal form of what was rejected. */
    public WeaveResult withHints(List<String> repairHints) {
        return new WeaveResult(status, changed, errorCode, diagnostics, targetFile, warnings, category,
            changedMembers, repairHints, appliedFixups, wholeFileReprint);
    }

    public int exitCode() {
        return switch (status) {
            case "applied" -> 0;
            case "no_op" -> 2;
            default -> ErrorCode.valueOf(errorCode).exitCode();
        };
    }
}
