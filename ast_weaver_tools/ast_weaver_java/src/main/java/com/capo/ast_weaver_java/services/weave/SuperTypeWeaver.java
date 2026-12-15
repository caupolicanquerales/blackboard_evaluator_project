package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.NodeList;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.type.ClassOrInterfaceType;

import java.util.List;

/**
 * Applies the payload's supertype clauses to the owner type: the frozen tests decide that
 * an adapter IS-A its port ({@code isInstanceOf(TelemetryStreamGateway.class)}), and only
 * this stage can put that clause on the class header. Additive for implements and
 * interface-extends clauses; a class's single superclass is replaced. Identity is the AST
 * type (simple vs qualified names agree, type arguments are compared), so re-weaving converges.
 */
public final class SuperTypeWeaver {

    private SuperTypeWeaver() {
    }

    public static boolean apply(TypeDeclaration<?> owner, String extendsType, List<String> implementsTypes,
            List<String> permitsTypes, PayloadParser parser) {
        return apply(owner, extendsType, implementsTypes, permitsTypes, parser, warning -> { });
    }

    /** {@code warn} receives a message whenever a clause the file already had is REPLACED (a class's superclass). */
    public static boolean apply(TypeDeclaration<?> owner, String extendsType, List<String> implementsTypes,
            List<String> permitsTypes, PayloadParser parser, java.util.function.Consumer<String> warn) {
        boolean changed = false;
        if (owner instanceof ClassOrInterfaceDeclaration type) {
            if (type.isInterface()) {
                // Interfaces spell every supertype as extends, and may have several.
                if (!extendsType.isBlank()) {
                    changed |= addIfAbsent(type.getExtendedTypes(), extendsType, parser);
                }
            } else {
                changed |= replaceSuperclass(type, extendsType, parser, warn);
            }
            for (String supertype : implementsTypes) {
                if (supertype.isBlank()) {
                    continue;
                }
                changed |= addIfAbsent(type.isInterface() ? type.getExtendedTypes() : type.getImplementedTypes(),
                    supertype, parser);
            }
            changed |= applyPermits(type, permitsTypes, parser);
        } else if (owner instanceof RecordDeclaration record) {
            changed |= addAll(record.getImplementedTypes(), implementsTypes, parser);
        } else if (owner instanceof EnumDeclaration enumType) {
            changed |= addAll(enumType.getImplementedTypes(), implementsTypes, parser);
        }
        return changed;
    }

    /** {@code permits} clauses make the type {@code sealed}; additive like every clause. */
    private static boolean applyPermits(ClassOrInterfaceDeclaration type, List<String> permits,
            PayloadParser parser) {
        boolean changed = false;
        for (String permitted : permits) {
            if (permitted.isBlank()) {
                continue;
            }
            if (!type.hasModifier(Modifier.Keyword.SEALED)) {
                type.addModifier(Modifier.Keyword.SEALED);
                changed = true;
            }
            changed |= addIfAbsent(type.getPermittedTypes(), permitted, parser);
        }
        return changed;
    }

    /** A class has exactly one superclass: the payload's clause REPLACES whatever is there
     *  (placeholder or not); an identical clause - type arguments included - is a no-op. */
    private static boolean replaceSuperclass(ClassOrInterfaceDeclaration type, String extendsType,
            PayloadParser parser, java.util.function.Consumer<String> warn) {
        if (extendsType.isBlank()) {
            return false;
        }
        ClassOrInterfaceType wanted = parser.classType(extendsType);
        NodeList<ClassOrInterfaceType> current = type.getExtendedTypes();
        if (current.size() == 1 && Identity.sameWithArguments(current.get(0), wanted)) {
            return false;
        }
        if (!current.isEmpty()) {
            warn.accept("superclass of '" + type.getNameAsString() + "' REPLACED: '" + current.get(0).asString()
                + "' -> '" + wanted.asString() + "'");
        }
        current.clear();
        current.add(wanted);
        return true;
    }

    private static boolean addAll(NodeList<ClassOrInterfaceType> clauses, List<String> names, PayloadParser parser) {
        boolean changed = false;
        for (String name : names) {
            if (!name.isBlank()) {
                changed |= addIfAbsent(clauses, name, parser);
            }
        }
        return changed;
    }

    private static boolean addIfAbsent(NodeList<ClassOrInterfaceType> clauses, String text, PayloadParser parser) {
        ClassOrInterfaceType wanted = parser.classType(text);
        for (ClassOrInterfaceType clause : clauses) {
            if (Identity.sameWithArguments(clause, wanted)) {
                return false;
            }
        }
        clauses.add(wanted);
        return true;
    }
}
