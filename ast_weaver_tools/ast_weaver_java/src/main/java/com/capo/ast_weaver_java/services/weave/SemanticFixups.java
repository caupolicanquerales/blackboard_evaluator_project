package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.AccessSpecifier;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.expr.AssignExpr;
import com.github.javaparser.ast.expr.Expression;
import com.github.javaparser.ast.expr.FieldAccessExpr;
import com.github.javaparser.ast.expr.NameExpr;
import com.github.javaparser.ast.expr.ThisExpr;
import com.github.javaparser.ast.nodeTypes.NodeWithModifiers;

import java.util.ArrayList;
import java.util.List;

/**
 * JLS rules the payloads routinely violate, normalized as AST operations - never as text
 * edits. Each rule is a {@link Fixup}: a JLS reference, an {@code applies} test and an
 * {@code apply} rewrite, evaluated in order over EVERY type under the owner (nested types,
 * enums and records included). A new incident of this kind is one more entry in
 * {@link #FIXUPS}, not a change in the pipeline.
 */
public final class SemanticFixups {

    /** One JLS rule over a type declaration. */
    public interface Fixup {

        /** The JLS section the rule enforces. */
        String jls();

        boolean applies(TypeDeclaration<?> type);

        /** Rewrites the type; returns one line per change made (empty when nothing had to change). */
        List<String> apply(TypeDeclaration<?> type);
    }

    private static final List<Fixup> FIXUPS = List.of(
        new RecordConstructorAccess(),
        new EnumConstructorAccess(),
        new InterfaceMethodWithBody(),
        new AbstractMethodWithBody(),
        new FinalFieldAssignedInMethod());

    private SemanticFixups() {
    }

    /**
     * Runs every registered fixup, in order, over the owner and every type nested in it, and
     * returns what was adjusted, one line per change: {@code [JLS 9.4.3] Api.size(): added 'default'}.
     */
    public static List<String> apply(TypeDeclaration<?> owner) {
        List<String> applied = new ArrayList<>();
        for (TypeDeclaration<?> type : new ArrayList<>(owner.findAll(TypeDeclaration.class))) {
            for (Fixup fixup : FIXUPS) {
                if (fixup.applies(type)) {
                    fixup.apply(type).forEach(change -> applied.add("[JLS " + fixup.jls() + "] " + change));
                }
            }
        }
        return applied;
    }

    /** JLS 8.10.3/8.10.4: a record's canonical and compact constructors carry the record's own access. */
    static final class RecordConstructorAccess implements Fixup {

        @Override
        public String jls() {
            return "8.10.4";
        }

        @Override
        public boolean applies(TypeDeclaration<?> type) {
            return type instanceof RecordDeclaration;
        }

        @Override
        public List<String> apply(TypeDeclaration<?> type) {
            List<String> changes = new ArrayList<>();
            if (!(type instanceof RecordDeclaration record)) {
                return changes;
            }
            String canonicalKey = Identity.paramKey(record.getParameters());
            for (BodyDeclaration<?> member : record.getMembers()) {
                boolean canonical = member instanceof CompactConstructorDeclaration
                    || (member instanceof ConstructorDeclaration ctor
                        && Identity.paramKey(ctor.getParameters()).equals(canonicalKey));
                if (canonical && member instanceof NodeWithModifiers<?> ctorNode
                        && ctorNode.getAccessSpecifier() != record.getAccessSpecifier()) {
                    applyAccess(ctorNode, record.getAccessSpecifier());
                    changes.add(record.getNameAsString() + ": canonical constructor access set to the record's ('"
                        + record.getAccessSpecifier().asString() + "')");
                }
            }
            return changes;
        }
    }

    /** JLS 8.9.2: an enum constructor is implicitly private and must not be public or protected. */
    static final class EnumConstructorAccess implements Fixup {

        @Override
        public String jls() {
            return "8.9.2";
        }

        @Override
        public boolean applies(TypeDeclaration<?> type) {
            return type instanceof EnumDeclaration;
        }

        @Override
        public List<String> apply(TypeDeclaration<?> type) {
            List<String> changes = new ArrayList<>();
            if (type instanceof EnumDeclaration enumType) {
                for (BodyDeclaration<?> member : enumType.getMembers()) {
                    if (member instanceof ConstructorDeclaration ctor
                            && (ctor.hasModifier(Modifier.Keyword.PUBLIC)
                                || ctor.hasModifier(Modifier.Keyword.PROTECTED))) {
                        ctor.removeModifier(Modifier.Keyword.PUBLIC);
                        ctor.removeModifier(Modifier.Keyword.PROTECTED);
                        changes.add(enumType.getNameAsString() + "." + ctor.getNameAsString()
                            + "(): removed 'public'/'protected' from the enum constructor");
                    }
                }
            }
            return changes;
        }
    }

    /** JLS 9.4.3: an interface method with a body must be {@code default}, {@code static} or {@code private}. */
    static final class InterfaceMethodWithBody implements Fixup {

        @Override
        public String jls() {
            return "9.4.3";
        }

        @Override
        public boolean applies(TypeDeclaration<?> type) {
            return type instanceof ClassOrInterfaceDeclaration declared && declared.isInterface();
        }

        @Override
        public List<String> apply(TypeDeclaration<?> type) {
            List<String> changes = new ArrayList<>();
            for (MethodDeclaration method : type.getMethods()) {
                if (method.getBody().isEmpty()) {
                    continue;
                }
                String label = type.getNameAsString() + "." + method.getNameAsString() + "()";
                if (method.hasModifier(Modifier.Keyword.ABSTRACT)) {
                    method.removeModifier(Modifier.Keyword.ABSTRACT);
                    changes.add(label + ": removed 'abstract' (the method has a body)");
                }
                boolean legal = method.isDefault() || method.isStatic() || method.isPrivate();
                if (!legal) {
                    method.addModifier(Modifier.Keyword.DEFAULT);
                    changes.add(label + ": added 'default' (an interface method with a body)");
                }
            }
            return changes;
        }
    }

    /** JLS 8.4.3.1: an abstract method has no body; a method the payload gave a body is not abstract. */
    static final class AbstractMethodWithBody implements Fixup {

        @Override
        public String jls() {
            return "8.4.3.1";
        }

        @Override
        public boolean applies(TypeDeclaration<?> type) {
            return type.getMethods().stream().anyMatch(m -> m.hasModifier(Modifier.Keyword.ABSTRACT) && m.getBody().isPresent());
        }

        @Override
        public List<String> apply(TypeDeclaration<?> type) {
            List<String> changes = new ArrayList<>();
            for (MethodDeclaration method : type.getMethods()) {
                if (method.hasModifier(Modifier.Keyword.ABSTRACT) && method.getBody().isPresent()) {
                    method.removeModifier(Modifier.Keyword.ABSTRACT);
                    changes.add(type.getNameAsString() + "." + method.getNameAsString()
                        + "(): removed 'abstract' (the method has a body)");
                }
            }
            return changes;
        }
    }

    /**
     * JLS 8.3.1.2 / 16: a blank {@code final} field can only be assigned by constructors and
     * initializers. A payload method that assigns it makes the field effectively mutable, so
     * the {@code final} is dropped (the method body is the intent).
     */
    static final class FinalFieldAssignedInMethod implements Fixup {

        @Override
        public String jls() {
            return "8.3.1.2";
        }

        @Override
        public boolean applies(TypeDeclaration<?> type) {
            return type instanceof ClassOrInterfaceDeclaration declared && !declared.isInterface()
                || type instanceof EnumDeclaration;
        }

        @Override
        public List<String> apply(TypeDeclaration<?> type) {
            List<String> changes = new ArrayList<>();
            for (FieldDeclaration field : type.getFields()) {
                if (!field.isFinal() || field.isStatic()
                        || field.getVariables().stream().anyMatch(v -> v.getInitializer().isPresent())) {
                    continue;
                }
                boolean assigned = field.getVariables().stream()
                    .anyMatch(variable -> type.getMethods().stream().anyMatch(m -> assigns(m, variable)));
                if (assigned) {
                    field.removeModifier(Modifier.Keyword.FINAL);
                    changes.add(type.getNameAsString() + "."
                        + field.getVariables().stream().map(VariableDeclarator::getNameAsString)
                            .collect(java.util.stream.Collectors.joining(", "))
                        + ": removed 'final' (a method assigns the field)");
                }
            }
            return changes;
        }

        private static boolean assigns(MethodDeclaration method, VariableDeclarator field) {
            String name = field.getNameAsString();
            boolean shadowed = method.getParameters().stream().anyMatch(p -> p.getNameAsString().equals(name))
                || method.findAll(VariableDeclarator.class).stream().anyMatch(v -> v.getNameAsString().equals(name));
            return method.findAll(AssignExpr.class).stream().anyMatch(assign -> {
                Expression target = assign.getTarget();
                return target instanceof FieldAccessExpr access && access.getScope() instanceof ThisExpr
                        && access.getNameAsString().equals(name)
                    || (!shadowed && target instanceof NameExpr plain && plain.getNameAsString().equals(name));
            });
        }
    }

    private static void applyAccess(NodeWithModifiers<?> node, AccessSpecifier access) {
        if (node.getAccessSpecifier() == access) {
            return;
        }
        node.removeModifier(Modifier.Keyword.PUBLIC, Modifier.Keyword.PRIVATE, Modifier.Keyword.PROTECTED);
        switch (access) {
            case PUBLIC -> node.addModifier(Modifier.Keyword.PUBLIC);
            case PRIVATE -> node.addModifier(Modifier.Keyword.PRIVATE);
            case PROTECTED -> node.addModifier(Modifier.Keyword.PROTECTED);
            case NONE -> {
            }
        }
    }
}
