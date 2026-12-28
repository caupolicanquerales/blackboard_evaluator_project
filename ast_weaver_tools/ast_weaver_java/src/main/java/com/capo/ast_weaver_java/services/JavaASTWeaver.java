package com.capo.ast_weaver_java.services;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.weave.AnnotationWeaver;
import com.capo.ast_weaver_java.services.weave.Operation;
import com.capo.ast_weaver_java.services.weave.OperationExecutor;
import com.capo.ast_weaver_java.services.weave.ImportWeaver;
import com.capo.ast_weaver_java.services.weave.MemberWeaver;
import com.capo.ast_weaver_java.services.weave.LegacyPayloadAdapter;
import com.capo.ast_weaver_java.services.weave.PayloadException;
import com.capo.ast_weaver_java.services.weave.PayloadParser;
import com.capo.ast_weaver_java.services.weave.Preflight;
import com.capo.ast_weaver_java.services.weave.ErrorCode;
import com.capo.ast_weaver_java.services.weave.SemanticFixups;
import com.capo.ast_weaver_java.services.weave.SourceFiles;
import com.capo.ast_weaver_java.services.weave.SuperTypeWeaver;
import com.capo.ast_weaver_java.services.weave.TypeDeclarations;
import com.capo.ast_weaver_java.services.weave.TypeSkeletons;
import com.capo.ast_weaver_java.services.weave.WeaveContext;
import com.capo.ast_weaver_java.services.weave.WeaveException;
import com.capo.ast_weaver_java.services.weave.WeaveOptions;
import com.capo.ast_weaver_java.services.weave.WeaveResult;
import com.github.javaparser.ParseProblemException;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Objects;

/**
 * Weaves a {@link CoderChangesPayload} into a Java source file: a thin orchestration of
 * the single-responsibility services in {@code services.weave}. No language knowledge and
 * no file mechanics live here - the pipeline only decides the ORDER of the stages:
 *
 * <pre>
 * Preflight        -> every pre-I/O check + kind, type path, package (one PAYLOAD_INVALID report)
 * TypeSkeletons /   -> AST shell or load + FileSnapshot   (the canvas)
 * SourceFiles
 * ImportWeaver      -> payload.imports()
 * TypeDeclarations  -> the owner type inside the file
 * SuperTypeWeaver   -> payload extends/implements/permits clauses
 * AnnotationWeaver  -> type annotations
 * OperationExecutor -> ONE ordered list of Operations, whatever channel produced them:
 *                       explicit operations[] first, then members[], declarations[] and the
 *                       legacy method (all PATCH). ADD/PATCH/REPLACE merge via DeclarationWeaver
 *                       -> MemberWeaver -> NodeMerger by AST identity; REMOVE/RENAME locate the
 *                       twin by the same Identity (owner, then nested types; record components).
 *                       Every fragment is accounted added/replaced/unchanged/removed/renamed.
 * ImportWeaver.verify -> clash-check only the imports this weave added (pre-existing ones warn)
 * SemanticFixups    -> JLS access rules the payloads violate (reported in appliedFixups[])
 * SourceFiles       -> RangeRenderer (only changed ranges), SyntaxGate (diffed against the
 *                       original), write-if-changed
 * </pre>
 *
 * <p>Channel order is fixed: {@code operations[]} is the ordered channel (a REMOVE/RENAME must act
 * before additions that reuse the name); {@code members[]}, {@code declarations[]} and the legacy
 * method are unordered sugar appended after it, all PATCH. To interleave steps, put them all in
 * {@code operations[]}.
 *
 * <h2>Managing a future failure</h2>
 * A failing payload names its member and the grammar rung that rejected it. The recovery
 * protocol: add it as a regression test against {@link com.capo.ast_weaver_java.services.weave.PayloadParser}
 * or {@code JavaASTWeaverGenericShapesTest}; in almost every case the ladder already
 * handles the shape and no code changes at all. Only a genuinely new JLS member context
 * adds a rung to {@code PayloadParser}, a new declaration kind registers a
 * {@code DeclarationKind} in {@code DeclarationKinds}, and a violation rule goes to
 * {@code SemanticFixups} - those are where language knowledge lives, and each is testable
 * on its own.
 */
public final class JavaASTWeaver {

    private JavaASTWeaver() {
    }

    public static WeaveResult weave(Path targetPath, CoderChangesPayload payload) throws IOException {
        return weave(targetPath, payload, WeaveOptions.NONE);
    }

    public static WeaveResult weave(Path targetPath, CoderChangesPayload payload, WeaveOptions options)
            throws IOException {
        Objects.requireNonNull(targetPath, "targetPath is required");
        Objects.requireNonNull(payload, "payload is required");
        Objects.requireNonNull(options, "options is required");
        WeaveResult[] outcome = new WeaveResult[1];
        try {
            SourceFiles.withLock(targetPath, options.environment(), SourceFiles.LOCK_TIMEOUT_MILLIS,
                () -> outcome[0] = weaveLocked(targetPath, payload, options));
        } finally {
            PayloadParser.releaseStandalone();   // pooled threads hold no weaver state between weaves (N14)
        }
        return outcome[0];
    }

    /** The target file's own parse failures are typed in {@code SourceFiles}; any other parse failure is payload text. */
    private static WeaveResult weaveLocked(Path targetPath, CoderChangesPayload payload, WeaveOptions options)
            throws IOException {
        try {
            return weaveChecked(targetPath, payload, options);
        } catch (ParseProblemException payloadText) {
            String first = payloadText.getProblems().isEmpty() ? "unknown parse problem"
                : payloadText.getProblems().get(0).getVerboseMessage();
            throw new PayloadException("payload text does not parse: " + first.lines().findFirst().orElse(first),
                payloadText);
        }
    }

    private static WeaveResult weaveChecked(Path targetPath, CoderChangesPayload payload, WeaveOptions options)
            throws IOException {
        WeaveContext ctx = WeaveContext.create(options);
        Preflight.Coordinates where = Preflight.check(payload, targetPath, options.policy());

        String kind = where.kind();
        List<String> typePath = where.typePath();
        String simpleTypeName = where.simpleTypeName();
        List<String> typeParameters = where.typeParameters();
        boolean newFile = !Files.isRegularFile(targetPath);

        CompilationUnit cu = newFile
            ? TypeSkeletons.emptyUnit(where.packageName())
            : SourceFiles.loadExisting(ctx, targetPath);
        requireFileMatchesType(cu, typePath.get(0), targetPath, newFile);

        ctx.record("imports", ImportWeaver.apply(cu, payload.imports(), ctx.parser()));
        TypeDeclaration<?> owner = TypeDeclarations.findOrCreate(cu, typePath, kind, typeParameters, newFile);
        String ownerKind = requireKindMatchesOwner(payload, kind, owner);
        ctx.record("supertypes", SuperTypeWeaver.apply(owner, payload.extendsType(), payload.implementsTypes(),
            payload.permitsTypes(), ctx.parser(), newFile ? warning -> { } : ctx::warn));
        SuperTypeWeaver.warnUnsupported(owner, payload.extendsType(), payload.implementsTypes(),
            payload.permitsTypes(), ctx::warn);
        ctx.record("annotations", AnnotationWeaver.applyAll(owner, payload.annotations(), ctx.parser()));
        ctx.record("operations", OperationExecutor.run(ctx, cu, owner,
            operationsOf(ctx, owner, payload, ownerKind), baseName(targetPath)));
        ImportWeaver.verify(ctx, cu);
        List<String> fixups = SemanticFixups.apply(owner);
        ctx.appliedFixups().addAll(fixups);
        ctx.record("semantic-fixups", !fixups.isEmpty());

        boolean written = SourceFiles.writeValidated(ctx, targetPath, cu, newFile);
        return resultOf(ctx, targetPath, newFile, written);
    }

    /**
     * Every input channel as one ordered list of typed steps: explicit {@code operations[]}
     * first (a REMOVE/RENAME must act before the additions that may reuse the name), then
     * {@code members[]}, {@code declarations[]} and the legacy method payload, all PATCH.
     */
    private static List<Operation> operationsOf(WeaveContext ctx, TypeDeclaration<?> owner,
            CoderChangesPayload payload, String ownerKind) {
        List<Operation> operations = new ArrayList<>(Operation.explicit(payload));
        payload.members().stream().filter(text -> text != null && !text.isBlank())
            .forEach(text -> operations.add(Operation.of(Operation.Type.PATCH, text)));
        payload.declarations().forEach(text -> operations.add(Operation.of(Operation.Type.PATCH, text)));
        if (!payload.method().isBlank()) {
            operations.add(Operation.deferred(Operation.Type.PATCH,
                () -> LegacyPayloadAdapter.declarationOf(ctx, owner, payload, ownerKind)));
        }
        return operations;
    }

    private static String baseName(Path targetPath) {
        String name = targetPath.getFileName().toString();
        return name.endsWith(".java") ? name.substring(0, name.length() - 5) : name;
    }

    /**
     * The owner decides what the type is. A payload that explicitly names another kind is a
     * contradiction (splicing would silently do nothing or emit illegal Java), so it is
     * refused; an unspecified kind simply adopts the owner's. Returns the owner's kind.
     */
    private static String requireKindMatchesOwner(CoderChangesPayload payload, String payloadKind,
            TypeDeclaration<?> owner) {
        String actual = TypeDeclarations.kindOf(owner);
        boolean explicit = payload.kind() != null && !payload.kind().isBlank();
        boolean agrees = actual.equals(payloadKind) || ("exception".equals(payloadKind) && "class".equals(actual));
        if (explicit && !agrees) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "payload kind '" + payloadKind + "' contradicts '"
                + owner.getNameAsString() + "', which is declared as " + actual)
                .withHint("send kind '" + actual + "' (or omit it) for the existing type");
        }
        return actual;
    }

    private static WeaveResult resultOf(WeaveContext ctx, Path targetPath, boolean newFile, boolean written) {
        if (!written) {
            return WeaveResult.noOp(targetPath.toString(),
                List.of("rendered source is identical to the file on disk"), ctx.warnings())
                .withChangedMembers(ctx.memberOutcomes()).withAppliedFixups(ctx.appliedFixups());
        }
        List<String> stages = ctx.changedStages();
        String summary = newFile ? "created new file"
            : "modified stages: " + (stages.isEmpty() ? "formatting" : String.join(", ", stages));
        return WeaveResult.applied(targetPath.toString(), List.of(summary), ctx.warnings())
            .withWholeFileReprint(ctx.wholeFileReprint())
            .withChangedMembers(ctx.memberOutcomes()).withAppliedFixups(ctx.appliedFixups());
    }

    /** A public top-level type the weave would create in an existing file must be legal there:
     *  it lives in the file of the same name. */
    private static void requireFileMatchesType(CompilationUnit cu, String topLevel, Path targetPath,
            boolean newFile) {
        boolean declared = cu.getTypes().stream().anyMatch(type -> type.getNameAsString().equals(topLevel));
        String fileName = targetPath.getFileName().toString();
        String expected = fileName.endsWith(".java") ? fileName.substring(0, fileName.length() - 5) : fileName;
        if (!newFile && !declared && !topLevel.equals(expected)) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "public type '" + topLevel
                + "' must live in '" + topLevel + ".java', not '" + fileName + "'");
        }
    }
}
