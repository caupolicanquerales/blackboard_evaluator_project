package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.body.AnnotationDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Structural views of a type declaration: what kind it really is, everything it declares
 * in javac's reading order, and where the payload's type lives in a compilation unit.
 */
public final class TypeDeclarations {

    private TypeDeclarations() {
    }

    /** The kind a merged owner really is, which is what decides the grammar ladder. */
    public static String kindOf(TypeDeclaration<?> owner) {
        if (owner instanceof RecordDeclaration) {
            return "record";
        }
        if (owner instanceof EnumDeclaration) {
            return "enum";
        }
        if (owner instanceof AnnotationDeclaration) {
            return "annotation";
        }
        if (owner instanceof ClassOrInterfaceDeclaration declared && declared.isInterface()) {
            return "interface";
        }
        return "class";
    }

    /**
     * Every member the owner declares, in the order javac reads them. JavaParser keeps
     * enum constants in a separate {@code getEntries()} list that {@code getMembers()}
     * omits, so identity scans must see both or re-weaving duplicates a constant.
     */
    public static List<BodyDeclaration<?>> all(TypeDeclaration<?> owner) {
        if (owner instanceof EnumDeclaration enumType) {
            List<BodyDeclaration<?>> all = new ArrayList<>(enumType.getEntries());
            all.addAll(enumType.getMembers());
            return all;
        }
        return new ArrayList<>(owner.getMembers());
    }

    /**
     * The payload's type, resolved along its explicit outer-to-inner path: the first element
     * is looked up among the file's top-level types, every further element among the
     * member types of the previous one - never by a greedy search of the whole tree. A
     * missing type is created from the same shell the new-file path uses (intermediate
     * outers as plain classes, nested classes {@code static}). A missing RECORD in an
     * existing file is refused (PAYLOAD_INVALID): its header cannot be woven into a file
     * that does not declare it. A payload that declares type parameters ({@code Box<T>})
     * upgrades an existing shell that has none; a shell that already carries parameters
     * keeps its own (never re-added, so re-weaving stays idempotent).
     */
    public static TypeDeclaration<?> findOrCreate(CompilationUnit cu, List<String> path, String kind,
            List<String> typeParameters, boolean creatingFile) {
        TypeDeclaration<?> current = null;
        for (int depth = 0; depth < path.size(); depth++) {
            String name = path.get(depth);
            boolean last = depth == path.size() - 1;
            Optional<TypeDeclaration<?>> found = childNamed(cu, current, name);
            if (found.isPresent()) {
                current = found.get();
                continue;
            }
            if (last && "record".equals(kind) && !creatingFile) {
                throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "Record '" + name + "' is not declared in"
                    + " the target file and a record header cannot be woven into a file that does not"
                    + " declare it: create the record from its components first");
            }
            String shellKind = last ? kind : "class";
            TypeDeclaration<?> created = TypeSkeletons.shell(shellKind, name, last ? typeParameters : List.of());
            if (current == null) {
                cu.addType(created);
            } else {
                if (created instanceof ClassOrInterfaceDeclaration declared && !declared.isInterface()) {
                    created.addModifier(Modifier.Keyword.STATIC);
                }
                current.addMember(created);
            }
            current = created;
        }
        if (!typeParameters.isEmpty() && current instanceof ClassOrInterfaceDeclaration shell
                && shell.getTypeParameters().isEmpty()) {
            for (String parameter : typeParameters) {
                if (!parameter.isBlank()) {
                    shell.addTypeParameter(parameter);
                }
            }
        }
        return current;
    }

    private static Optional<TypeDeclaration<?>> childNamed(CompilationUnit cu, TypeDeclaration<?> parent,
            String name) {
        List<? extends BodyDeclaration<?>> scope = parent == null ? cu.getTypes() : parent.getMembers();
        for (BodyDeclaration<?> candidate : scope) {
            if (candidate instanceof TypeDeclaration<?> type && type.getNameAsString().equals(name)) {
                return Optional.of(type);
            }
        }
        return Optional.empty();
    }
}
