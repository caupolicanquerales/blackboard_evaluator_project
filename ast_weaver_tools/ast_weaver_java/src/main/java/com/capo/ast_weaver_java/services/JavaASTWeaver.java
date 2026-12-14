package com.capo.ast_weaver_java.services;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.weave.AnnotationWeaver;
import com.capo.ast_weaver_java.services.weave.ImportWeaver;
import com.capo.ast_weaver_java.services.weave.MemberWeaver;
import com.capo.ast_weaver_java.services.weave.MethodWeaver;
import com.capo.ast_weaver_java.services.weave.PayloadNames;
import com.capo.ast_weaver_java.services.weave.PayloadValidator;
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
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Objects;

/**
 * Weaves a {@link CoderChangesPayload} into a Java source file: a thin orchestration of
 * the single-responsibility services in {@code services.weave}. No language knowledge and
 * no file mechanics live here - the pipeline only decides the ORDER of the stages:
 *
 * <pre>
 * PayloadValidator-> fail-fast cross-field rules     (before any I/O)
 * PayloadNames      -> kind, type, package            (where and as what)
 * TypeSkeletons /   -> AST shell or load + preserve   (the canvas)
 * SourceFiles
 * ImportWeaver      -> payload.imports()
 * TypeDeclarations  -> the owner type inside the file
 * SuperTypeWeaver   -> payload extends/implements clauses (adapters IS-A their port)
 * PayloadParser     -> every member text via the context ladder (per-weave WeaveContext)
 * MemberWeaver      -> merge by AST identity (replace twins, never duplicate)
 * AnnotationWeaver  -> type annotations
 * MethodWeaver      -> target method + body, or interface signature
 * SemanticFixups    -> JLS access rules the payloads violate
 * SourceFiles       -> render, SyntaxGate, write-if-changed
 * </pre>
 *
 * <h2>Managing a future failure</h2>
 * A failing payload names its member and the grammar rung that rejected it. The recovery
 * protocol: add it as a regression test against {@link com.capo.ast_weaver_java.services.weave.PayloadParser}
 * or {@code JavaASTWeaverGenericShapesTest}; in almost every case the ladder already
 * handles the shape and no code changes at all. Only a genuinely new JLS member context
 * adds a rung to {@code PayloadParser}, an identity rule to {@code MemberIdentity}, or a
 * violation rule to {@code SemanticFixups} - those are the only classes that hold
 * language knowledge, and they are independently testable.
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
        SourceFiles.withLock(targetPath, () -> outcome[0] = weaveLocked(targetPath, payload, options));
        return outcome[0];
    }

    private static WeaveResult weaveLocked(Path targetPath, CoderChangesPayload payload, WeaveOptions options)
            throws IOException {
        PayloadValidator.validate(payload, targetPath);
        WeaveContext ctx = WeaveContext.create(options);

        String kind = PayloadNames.normalizeKind(payload.kind());
        requireSomethingToSplice(payload, kind);
        List<String> typePath = PayloadNames.typePath(payload.export());
        String simpleTypeName = PayloadNames.simpleTypeName(payload.export());
        List<String> typeParameters = PayloadNames.typeParameters(payload.export());
        boolean newFile = !Files.isRegularFile(targetPath);

        CompilationUnit cu = newFile
            ? TypeSkeletons.emptyUnit(PayloadNames.packageOf(payload.export(), targetPath))
            : SourceFiles.loadExisting(ctx, targetPath);
        requireFileMatchesType(cu, typePath.get(0), targetPath, newFile);

        ctx.record("imports", ImportWeaver.apply(cu, payload.imports(), ctx.parser()));
        TypeDeclaration<?> owner = TypeDeclarations.findOrCreate(cu, typePath, kind, typeParameters, newFile);
        ctx.record("supertypes", SuperTypeWeaver.apply(owner, payload.extendsType(),
            payload.implementsTypes(), payload.permitsTypes(), ctx.parser()));
        ctx.record("members", MemberWeaver.merge(owner,
            ctx.parser().members(payload.members(), TypeDeclarations.kindOf(owner), simpleTypeName),
            newFile && owner instanceof RecordDeclaration, ctx.parser()));
        ctx.record("annotations", AnnotationWeaver.applyAll(owner, payload.annotations(), ctx.parser()));
        ctx.record("method", changes(owner, () -> MethodWeaver.splice(ctx, owner, payload, kind)));
        ctx.record("semantic-fixups", changes(owner, () -> SemanticFixups.enforceConstructorAccess(owner)));

        boolean written = SourceFiles.writeValidated(ctx, targetPath, cu, newFile);
        return resultOf(ctx, targetPath, newFile, written);
    }

    private static WeaveResult resultOf(WeaveContext ctx, Path targetPath, boolean newFile, boolean written) {
        if (!written) {
            return WeaveResult.noOp(targetPath.toString(),
                List.of("rendered source is identical to the file on disk"), ctx.warnings());
        }
        List<String> stages = ctx.changedStages();
        String summary = newFile ? "created new file"
            : "modified stages: " + (stages.isEmpty() ? "formatting" : String.join(", ", stages));
        return WeaveResult.applied(targetPath.toString(), List.of(summary), ctx.warnings());
    }

    /** Whether the stage altered the owner's printed form. */
    private static boolean changes(TypeDeclaration<?> owner, Runnable stage) {
        String before = owner.toString();
        stage.run();
        return !before.equals(owner.toString());
    }

    private static void requireSomethingToSplice(CoderChangesPayload payload, String kind) {
        boolean signatureOnly = "interface".equals(kind) || "annotation".equals(kind);
        if (payload.body().isBlank() && payload.members().isEmpty() && !signatureOnly) {
            throw new IllegalArgumentException("payload body is empty for kind '" + kind
                + "': no member and no body: nothing would be spliced into '" + payload.method() + "'");
        }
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
