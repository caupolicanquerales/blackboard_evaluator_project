package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.expr.SimpleName;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Runs the internal pipeline: one ordered list of {@link Operation}s, whatever input channel
 * produced them. ADD/PATCH/REPLACE parse a declaration and merge it ({@link DeclarationWeaver});
 * REMOVE and RENAME locate their target by the same {@link Identity} the merge uses, so
 * "the same member" means one thing everywhere. Targets resolve in the owner first, then in its
 * nested types (a unique match only; an ambiguous one is refused), and a record's header
 * components are targets too (N5, N8).
 */
public final class OperationExecutor {

    private OperationExecutor() {
    }

    /** Returns whether the owner (or its file) changed. */
    public static boolean run(WeaveContext ctx, CompilationUnit cu, TypeDeclaration<?> owner,
            List<Operation> operations, String fileBaseName) {
        boolean changed = false;
        for (Operation operation : operations) {
            changed |= switch (operation.type()) {
                case ADD, PATCH, REPLACE -> operation.resolvedText()
                    .map(text -> DeclarationWeaver.apply(ctx, cu, owner, List.of(text), fileBaseName,
                        operation.type()))
                    .orElse(false);
                case REMOVE -> remove(ctx, owner, operation.target());
                case RENAME -> rename(ctx, owner, operation.target(), operation.newName());
            };
        }
        return changed;
    }

    private static boolean remove(WeaveContext ctx, TypeDeclaration<?> owner, String target) {
        boolean changed = false;
        for (BodyDeclaration<?> wanted : targetsOf(ctx, owner, target)) {
            if (removeComponent(ctx, owner, wanted)) {
                changed = true;
                continue;
            }
            Optional<Located> found = locate(owner, wanted);
            if (found.isEmpty()) {
                ctx.memberOutcomes().add("unchanged (absent) " + Identity.keyOf(wanted));
                ctx.warn("REMOVE target not found: " + Identity.keyOf(wanted)
                    + " (searched the owner and its nested types; a sibling top-level type needs its own"
                    + " targetFile/export)");
                continue;
            }
            TypeDeclaration<?> container = found.get().container();
            BodyDeclaration<?> existing = found.get().member();
            if (existing instanceof EnumConstantDeclaration constant
                    && container instanceof EnumDeclaration enumType) {
                enumType.getEntries().remove(constant);
            } else if (existing instanceof FieldDeclaration field && field.getVariables().size() > 1
                    && wanted instanceof FieldDeclaration wantedField) {
                field.getVariables().removeIf(variable -> wantedField.getVariables().stream()
                    .anyMatch(w -> w.getNameAsString().equals(variable.getNameAsString())));
                if (field.getVariables().isEmpty()) {
                    field.remove();   // the last variable went: an empty 'int ;' is not Java (N3)
                }
            } else {
                existing.remove();
            }
            ctx.memberOutcomes().add("removed " + Identity.keyOf(wanted) + scopeOf(owner, container));
            ctx.warn("REMOVE does not update references to '" + Identity.keyOf(wanted)
                + "' elsewhere in the project");
            changed = true;
        }
        return changed;
    }

    private static boolean rename(WeaveContext ctx, TypeDeclaration<?> owner, String target, String newName) {
        boolean changed = false;
        for (BodyDeclaration<?> wanted : targetsOf(ctx, owner, target)) {
            if (alreadyRenamed(owner, wanted, newName)) {
                // D6: the old name is gone and the new one already holds this declaration: nothing to do
                ctx.memberOutcomes().add("unchanged (already renamed to " + newName + ")");
                continue;
            }
            if (renameComponent(ctx, owner, wanted, newName)) {
                changed = true;
                continue;
            }
            Optional<Located> found = locate(owner, wanted);
            if (found.isEmpty()) {
                throw new PayloadException("RENAME target not found: " + Identity.keyOf(wanted)
                    + " (searched the owner and its nested types)")
                    .withHint("send the declaration exactly as it is in the file, without its body;"
                        + " for a sibling top-level type set targetFile/export to it");
            }
            TypeDeclaration<?> container = found.get().container();
            BodyDeclaration<?> twin = found.get().member();
            String oldKey = Identity.keyOf(twin);
            recordNameEdit(ctx, twin, wanted, newName);   // N12: rewrite only the identifier's range
            applyName(twin, wanted, newName);
            String newKey = Identity.keyOf(twin);
            long clashes = TypeDeclarations.all(container).stream()
                .filter(member -> member != twin && Identity.sameMember(member, twin)).count();
            if (clashes > 0) {
                throw new PayloadException("RENAME to '" + newName + "' collides with an existing member: " + newKey);
            }
            ctx.memberOutcomes().add("renamed " + oldKey + " -> " + newKey + scopeOf(owner, container));
            ctx.warn("RENAME does not update references to '" + oldKey + "' elsewhere in the project");
            changed = true;
        }
        return changed;
    }

    /**
     * D6: a RENAME is already done when its old declaration is absent and the same declaration, spelled
     * with the new name, is present (a record component: the new component of the same type).
     */
    private static boolean alreadyRenamed(TypeDeclaration<?> owner, BodyDeclaration<?> wanted, String newName) {
        if (owner instanceof RecordDeclaration record && wanted instanceof FieldDeclaration field
                && field.getVariables().size() == 1 && componentTarget(owner, wanted).isEmpty()) {
            return record.getParameters().stream().anyMatch(p -> p.getNameAsString().equals(newName)
                && Identity.same(p.getType(), field.getCommonType()));
        }
        if (locate(owner, wanted).isPresent()) {
            return false;   // the old declaration still exists: a real rename
        }
        BodyDeclaration<?> renamed = wanted.clone();
        try {
            applyName(renamed, wanted, newName);
        } catch (PayloadException notRenamable) {
            return false;
        }
        return locate(owner, renamed).isPresent();
    }

    // --- record header components (N5) ---

    /** A single-variable field target on a record names a header component: remove it there. */
    private static boolean removeComponent(WeaveContext ctx, TypeDeclaration<?> owner, BodyDeclaration<?> wanted) {
        Optional<Parameter> component = componentTarget(owner, wanted);
        if (component.isEmpty()) {
            return false;
        }
        ((RecordDeclaration) owner).getParameters().remove(component.get());
        ctx.memberOutcomes().add("removed component " + component.get().getNameAsString());
        ctx.warn("REMOVE does not update references to '" + component.get().getNameAsString()
            + "' elsewhere in the project");
        return true;
    }

    /** A single-variable field target on a record names a header component: rename it there. */
    private static boolean renameComponent(WeaveContext ctx, TypeDeclaration<?> owner, BodyDeclaration<?> wanted,
            String newName) {
        Optional<Parameter> component = componentTarget(owner, wanted);
        if (component.isEmpty()) {
            return false;
        }
        RecordDeclaration record = (RecordDeclaration) owner;
        String oldName = component.get().getNameAsString();
        boolean clashes = record.getParameters().stream()
                .anyMatch(p -> p != component.get() && p.getNameAsString().equals(newName))
            || record.getFields().stream()
                .flatMap(field -> field.getVariables().stream())
                .anyMatch(variable -> variable.getNameAsString().equals(newName));
        if (clashes) {
            throw new PayloadException("RENAME to '" + newName + "' collides with an existing component or field"
                + " of record '" + record.getNameAsString() + "'");
        }
        component.get().setName(newName);
        ctx.memberOutcomes().add("renamed component " + oldName + " -> " + newName);
        ctx.warn("RENAME does not update references to '" + oldName + "' elsewhere in the project");
        return true;
    }

    /** The header component a single-variable field target names; a type mismatch is refused precisely. */
    private static Optional<Parameter> componentTarget(TypeDeclaration<?> owner, BodyDeclaration<?> wanted) {
        if (!(owner instanceof RecordDeclaration record) || !(wanted instanceof FieldDeclaration field)
                || field.getVariables().size() != 1) {
            return Optional.empty();
        }
        VariableDeclarator variable = field.getVariable(0);
        Optional<Parameter> component = record.getParameters().stream()
            .filter(p -> p.getNameAsString().equals(variable.getNameAsString())).findFirst();
        if (component.isPresent() && !Identity.same(component.get().getType(), variable.getType())) {
            throw new PayloadException("record component '" + variable.getNameAsString() + "' is declared as '"
                + component.get().getType().asString() + "' but the target spells '"
                + variable.getType().asString() + "'")
                .withHint("spell the component's declared type in the target");
        }
        return component;
    }

    // --- node-local identifier edits for RENAME (N12) ---

    /**
     * Records the original-source range of the identifier being renamed, so {@link RangeRenderer}
     * rewrites only that range and the rest of the member keeps its exact formatting. Captured
     * BEFORE the name is mutated (the loaded range is still the original's).
     */
    private static void recordNameEdit(WeaveContext ctx, BodyDeclaration<?> twin, BodyDeclaration<?> wanted,
            String newName) {
        Optional<FileSnapshot> snapshot = ctx.snapshot();
        SimpleName name = nameNodeOf(twin, wanted);
        if (snapshot.isEmpty() || name == null || name.getRange().isEmpty()) {
            return;   // a new file (no snapshot) is printed whole anyway
        }
        LineIndex lines = snapshot.get().lines;
        ctx.recordNameEdit(twin, lines.startOffset(name.getRange().get()),
            lines.endOffset(name.getRange().get()), newName);
    }

    private static SimpleName nameNodeOf(BodyDeclaration<?> twin, BodyDeclaration<?> wanted) {
        if (twin instanceof MethodDeclaration method) {
            return method.getName();
        }
        if (twin instanceof TypeDeclaration<?> type) {
            return type.getName();
        }
        if (twin instanceof EnumConstantDeclaration constant) {
            return constant.getName();
        }
        if (twin instanceof FieldDeclaration field && wanted instanceof FieldDeclaration wantedField) {
            String old = wantedField.getVariable(0).getNameAsString();
            return field.getVariables().stream()
                .filter(variable -> variable.getNameAsString().equals(old)).findFirst()
                .map(VariableDeclarator::getName).orElse(null);
        }
        return null;
    }

    // --- target resolution: owner first, then nested types (N8) ---

    private record Located(TypeDeclaration<?> container, BodyDeclaration<?> member) {
    }

    /**
     * The owner's own member wins; otherwise the nested types are searched in declaration order.
     * Exactly one nested match acts there; several are an ambiguity the payload must resolve by
     * setting {@code export} to the nested type that owns the member.
     */
    private static Optional<Located> locate(TypeDeclaration<?> owner, BodyDeclaration<?> wanted) {
        Optional<BodyDeclaration<?>> twin = twinOf(owner, wanted);
        if (twin.isPresent()) {
            return Optional.of(new Located(owner, twin.get()));
        }
        List<Located> nested = new ArrayList<>();
        for (TypeDeclaration<?> nestedType : owner.findAll(TypeDeclaration.class)) {
            if (nestedType != owner) {
                twinOf(nestedType, wanted).ifPresent(member -> nested.add(new Located(nestedType, member)));
            }
        }
        if (nested.size() > 1) {
            String paths = nested.stream().map(located -> pathOf(owner, located.container()))
                .reduce((a, b) -> a + ", " + b).orElseThrow();
            throw new PayloadException("target '" + Identity.keyOf(wanted) + "' is ambiguous: declared in " + paths)
                .withHint("set export to the nested type that owns it (e.g. '"
                    + pathOf(owner, nested.get(0).container()) + "')");
        }
        return nested.isEmpty() ? Optional.empty() : Optional.of(nested.get(0));
    }

    /** The accounting suffix when the target acted inside a nested type. */
    private static String scopeOf(TypeDeclaration<?> owner, TypeDeclaration<?> container) {
        return container == owner ? "" : " (in " + pathOf(owner, container) + ")";
    }

    /** The dotted type path from the owner down to {@code type}, both ends included by name. */
    private static String pathOf(TypeDeclaration<?> owner, TypeDeclaration<?> type) {
        StringBuilder path = new StringBuilder(type.getNameAsString());
        Node current = type.getParentNode().orElse(null);
        while (current != null && current != owner) {
            if (current instanceof TypeDeclaration<?> declared) {
                path.insert(0, declared.getNameAsString() + ".");
            }
            current = current.getParentNode().orElse(null);
        }
        return path.toString();
    }

    private static void applyName(BodyDeclaration<?> twin, BodyDeclaration<?> wanted, String newName) {
        if (twin instanceof MethodDeclaration method) {
            method.setName(newName);
        } else if (twin instanceof FieldDeclaration field && wanted instanceof FieldDeclaration wantedField) {
            String old = wantedField.getVariable(0).getNameAsString();
            VariableDeclarator variable = field.getVariables().stream()
                .filter(v -> v.getNameAsString().equals(old)).findFirst().orElseThrow();
            variable.setName(newName);
        } else if (twin instanceof TypeDeclaration<?> type) {
            type.setName(newName);
        } else if (twin instanceof EnumConstantDeclaration constant) {
            constant.setName(newName);
        } else if (twin instanceof ConstructorDeclaration) {
            throw new PayloadException("a constructor is renamed by renaming its type, not by RENAME");
        } else {
            throw new PayloadException("RENAME is not supported for " + Identity.keyOf(twin));
        }
    }

    private static List<BodyDeclaration<?>> targetsOf(WeaveContext ctx, TypeDeclaration<?> owner, String target) {
        String text = target.trim();
        // A target is a declaration without its body: as written, then closed with ';' (method,
        // field) or '{}' (constructor, type).
        String[] candidates = {text, text + ";", text + " {}"};
        WeaveException firstFailure = null;
        for (String candidate : candidates) {
            try {
                return ctx.parser().member(candidate, TypeDeclarations.kindOf(owner), owner.getNameAsString());
            } catch (WeaveException notThisSpelling) {
                firstFailure = firstFailure == null ? notThisSpelling : firstFailure;
            }
        }
        // A shape only a nested type's context accepts (an enum constant, a compact constructor)
        // is tried in each nested type's context, in declaration order (N8).
        for (TypeDeclaration<?> nested : owner.findAll(TypeDeclaration.class)) {
            if (nested == owner) {
                continue;
            }
            for (String candidate : candidates) {
                try {
                    return ctx.parser().member(candidate, TypeDeclarations.kindOf(nested), nested.getNameAsString());
                } catch (WeaveException notThisContext) {
                    // try the next nested type
                }
            }
        }
        throw firstFailure;
    }

    private static Optional<BodyDeclaration<?>> twinOf(TypeDeclaration<?> owner, BodyDeclaration<?> wanted) {
        return TypeDeclarations.all(owner).stream().filter(member -> Identity.sameMember(member, wanted))
            .findFirst();
    }
}
