package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ParseProblemException;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * The declaration-first channel: each payload entry is plain Java - a member, a method
 * with modifiers/generics/annotations, a constructor, a nested type, a whole type or a
 * whole compilation unit - and the grammar alone decides what it is. Nothing here
 * interprets intent: entries are parsed (compilation unit first, then the member ladder),
 * keyed by {@link Identity} and merged by {@link MemberWeaver}. A type that carries
 * the owner's own name contributes its members, annotations and record components to the
 * owner; any other type is merged as a nested type (member entry) or a sibling top-level
 * type (compilation-unit entry).
 */
public final class DeclarationWeaver {

    private DeclarationWeaver() {
    }

    /** Returns whether the owner or its compilation unit changed. */
    public static boolean apply(WeaveContext ctx, CompilationUnit cu, TypeDeclaration<?> owner,
            List<String> declarations, String fileBaseName) {
        return apply(ctx, cu, owner, declarations, fileBaseName, Operation.Type.PATCH);
    }

    /** {@code mode}: ADD, PATCH or REPLACE (see {@link MemberWeaver#merge}); what an existing twin means. */
    public static boolean apply(WeaveContext ctx, CompilationUnit cu, TypeDeclaration<?> owner,
            List<String> declarations, String fileBaseName, Operation.Type mode) {
        boolean changed = false;
        for (String raw : declarations) {
            if (raw == null || raw.isBlank()) {
                continue;
            }
            String text = stripFences(raw);
            Optional<CompilationUnit> unit = asCompilationUnit(ctx, text, owner);
            if (unit.isPresent()) {
                changed |= mergeUnit(ctx, cu, owner, unit.get(), fileBaseName, mode);
            } else {
                changed |= mergeMembers(ctx, owner, ctx.parser().member(text.trim(),
                    TypeDeclarations.kindOf(owner), owner.getNameAsString()), mode);
            }
        }
        return changed;
    }

    /** Markdown fences are transport noise, not Java: models wrap code in them. */
    static String stripFences(String text) {
        List<String> kept = new ArrayList<>();
        for (String line : text.strip().split("\\R", -1)) {
            if (!line.strip().startsWith("```")) {
                kept.add(line);
            }
        }
        return String.join("\n", kept);
    }

    /**
     * The compilation-unit rung fires only for text that is unmistakably a whole file: it
     * declares a package or imports, or carries a top-level type named like the owner.
     * A bare type declaration ({@code public interface Inner}, {@code enum Color}) is a
     * NESTED member of the owner and goes through the member ladder.
     */
    private static Optional<CompilationUnit> asCompilationUnit(WeaveContext ctx, String text,
            TypeDeclaration<?> owner) {
        try {
            CompilationUnit unit = ctx.parser().compilationUnit(text);
            boolean wholeFile = unit.getPackageDeclaration().isPresent() || !unit.getImports().isEmpty()
                || unit.getTypes().stream().anyMatch(type -> type.getNameAsString().equals(owner.getNameAsString()));
            return wholeFile ? Optional.of(unit) : Optional.empty();
        } catch (ParseProblemException notAUnit) {
            return Optional.empty();
        }
    }

    private static boolean mergeUnit(WeaveContext ctx, CompilationUnit cu, TypeDeclaration<?> owner,
            CompilationUnit unit, String fileBaseName, Operation.Type mode) {
        String declaredPackage = unit.getPackageDeclaration().map(p -> p.getNameAsString()).orElse(null);
        String filePackage = cu.getPackageDeclaration().map(p -> p.getNameAsString()).orElse("");
        if (declaredPackage != null && !declaredPackage.equals(filePackage)) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "declaration is in package '" + declaredPackage
                + "' but the target file is in '" + filePackage + "'")
                .withHint("drop the package clause or use the file's package");
        }
        boolean changed = false;
        List<String> imports = new ArrayList<>();
        for (ImportDeclaration declaration : unit.getImports()) {
            imports.add((declaration.isStatic() ? "static " : "") + declaration.getNameAsString()
                + (declaration.isAsterisk() ? ".*" : ""));
        }
        changed |= ImportWeaver.apply(cu, imports, ctx.parser());
        for (TypeDeclaration<?> type : new ArrayList<>(unit.getTypes())) {
            if (type.getNameAsString().equals(owner.getNameAsString())) {
                changed |= mergeOwnerType(ctx, owner, type, mode);
            } else if (type.isPublic() && !type.getNameAsString().equals(fileBaseName)) {
                throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "public top-level type '"
                    + type.getNameAsString() + "' must live in '" + type.getNameAsString() + ".java', not '"
                    + fileBaseName + ".java'")
                    .withHint("declare '" + type.getNameAsString() + "' without 'public', or as a nested member");
            } else if (cu.getTypes().stream().noneMatch(t -> t.getNameAsString().equals(type.getNameAsString()))) {
                cu.addType(type);
                ctx.memberOutcomes().add("added type " + type.getNameAsString());
                changed = true;
            } else {
                // an existing sibling top-level type is never silently dropped (N4): REPLACE swaps
                // its content wholesale, PATCH merges additively, ADD leaves it alone
                TypeDeclaration<?> sibling = cu.getTypes().stream()
                    .filter(t -> t.getNameAsString().equals(type.getNameAsString())).findFirst().orElseThrow();
                if (mode == Operation.Type.REPLACE) {
                    changed |= NodeMerger.replaceContents(sibling, type, ctx.memberOutcomes());
                    ctx.memberOutcomes().add("replaced type " + type.getNameAsString());
                } else if (mode == Operation.Type.PATCH) {
                    changed |= NodeMerger.mergeType(sibling, type, ctx.parser(), ctx.memberOutcomes(), ctx::warn);
                } else {
                    ctx.memberOutcomes().add("unchanged type " + type.getNameAsString());
                }
            }
        }
        return changed;
    }

    private static boolean mergeMembers(WeaveContext ctx, TypeDeclaration<?> owner,
            List<BodyDeclaration<?>> parsed, Operation.Type mode) {
        boolean changed = false;
        List<BodyDeclaration<?>> plain = new ArrayList<>();
        for (BodyDeclaration<?> node : parsed) {
            if (node instanceof TypeDeclaration<?> type && type.getNameAsString().equals(owner.getNameAsString())) {
                changed |= mergeOwnerType(ctx, owner, type, mode);
            } else {
                plain.add(node);
            }
        }
        return changed | MemberWeaver.merge(owner, plain, ctx.parser(), ctx.memberOutcomes(), mode, ctx::warn);
    }

    /** The owner's own name re-sent as a type: ADD leaves it alone, PATCH merges, REPLACE swaps (N4). */
    private static boolean mergeOwnerType(WeaveContext ctx, TypeDeclaration<?> owner, TypeDeclaration<?> type,
            Operation.Type mode) {
        if (mode == Operation.Type.ADD) {
            ctx.memberOutcomes().add("unchanged type " + owner.getNameAsString());
            return false;
        }
        if (mode == Operation.Type.REPLACE) {
            return NodeMerger.replaceContents(owner, type, ctx.memberOutcomes());
        }
        return NodeMerger.mergeType(owner, type, ctx.parser(), ctx.memberOutcomes(), ctx::warn);
    }
}
