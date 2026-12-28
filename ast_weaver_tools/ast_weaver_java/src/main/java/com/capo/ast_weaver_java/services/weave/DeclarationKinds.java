package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.body.AnnotationDeclaration;
import com.github.javaparser.ast.body.AnnotationMemberDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.InitializerDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.body.VariableDeclarator;
import com.github.javaparser.ast.expr.SimpleName;
import com.github.javaparser.ast.stmt.BlockStmt;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.function.Consumer;

/**
 * The one registry of declaration kinds (closed; DeclarationFirstTest fails when JavaParser grows
 * a declaration without an entry). Supporting a new kind is one {@link #register} call.
 */
final class DeclarationKinds {

    private static final Map<Class<?>, DeclarationKind<?>> REGISTRY = new LinkedHashMap<>();

    /** A declaration without an entry keys on its normalized text and merges its generic carriers. */
    private static final DeclarationKind<BodyDeclaration<?>> UNKNOWN =
        member -> "text " + Identity.canonical(member);

    static {
        register(CompactConstructorDeclaration.class, new CompactConstructorKind());
        register(ConstructorDeclaration.class, new ConstructorKind());
        register(MethodDeclaration.class, new MethodKind());
        register(AnnotationMemberDeclaration.class, new AnnotationMemberKind());
        register(EnumConstantDeclaration.class, new EnumConstantKind());
        register(FieldDeclaration.class, new FieldKind());
        // Initializer blocks carry no name: their identity is their own (normalized) text.
        register(InitializerDeclaration.class, member -> "init " + Identity.canonical(member));
        register(ClassOrInterfaceDeclaration.class, new ClassKind());
        register(EnumDeclaration.class, new EnumKind());
        register(RecordDeclaration.class, new RecordKind());
        register(AnnotationDeclaration.class, new AnnotationKind());    }

    private DeclarationKinds() {
    }

    private static <T extends BodyDeclaration<?>> void register(Class<T> declaration, DeclarationKind<T> kind) {
        if (TypeDeclaration.class.isAssignableFrom(declaration) && !(kind instanceof TypeKind<?>)) {
            throw new IllegalStateException(declaration.getSimpleName() + " declares a type: register a TypeKind");
        }
        REGISTRY.put(declaration, kind);
    }

    private static <T extends TypeDeclaration<?>> void register(Class<T> declaration, TypeKind<T> kind) {
        REGISTRY.put(declaration, kind);
    }

    static Set<Class<?>> registered() {
        return Collections.unmodifiableSet(REGISTRY.keySet());
    }

    /** The kind of this exact declaration class, so handing it that declaration back is type-safe. */
    @SuppressWarnings("unchecked")
    static DeclarationKind<BodyDeclaration<?>> of(BodyDeclaration<?> member) {
        DeclarationKind<?> kind = REGISTRY.get(member.getClass());
        return kind == null ? UNKNOWN : (DeclarationKind<BodyDeclaration<?>>) kind;
    }

    @SuppressWarnings("unchecked")
    static TypeKind<TypeDeclaration<?>> ofType(TypeDeclaration<?> type) {
        return (TypeKind<TypeDeclaration<?>>) REGISTRY.get(type.getClass());
    }

    // --- callables ---

    private static boolean sameCallable(com.github.javaparser.ast.body.CallableDeclaration<?> left, String leftKey,
            com.github.javaparser.ast.body.CallableDeclaration<?> right, String rightKey) {
        return leftKey.equals(rightKey)
            && Identity.sameErasure(left.getParameters(), Identity.variablesOf(left.getTypeParameters()),
                right.getParameters(), Identity.variablesOf(right.getTypeParameters()));
    }

    private static final class MethodKind implements DeclarationKind<MethodDeclaration> {
        @Override
        public String key(MethodDeclaration method) {
            return method.getNameAsString() + "(" + Identity.callableKey(method) + ")";
        }

        @Override
        public boolean same(MethodDeclaration left, String leftKey, MethodDeclaration right, String rightKey) {
            return sameCallable(left, leftKey, right, rightKey);
        }

        @Override
        public boolean patch(MethodDeclaration current, MethodDeclaration incoming, Merge merge) {
            return NodeMerger.patchMethod(current, incoming, merge.policy());
        }

        @Override
        public SimpleName nameNode(MethodDeclaration twin, BodyDeclaration<?> wanted) {
            return twin.getName();
        }

        @Override
        public void rename(MethodDeclaration twin, BodyDeclaration<?> wanted, String newName) {
            twin.setName(newName);
        }

        @Override
        public Optional<BlockStmt> body(MethodDeclaration method) {
            return method.getBody();
        }

        @Override
        public void setBody(MethodDeclaration method, BlockStmt body) {
            method.setBody(body);
        }
    }

    private static final class ConstructorKind implements DeclarationKind<ConstructorDeclaration> {
        @Override
        public String key(ConstructorDeclaration constructor) {
            return "ctor(" + Identity.callableKey(constructor) + ")";
        }

        @Override
        public boolean same(ConstructorDeclaration left, String leftKey, ConstructorDeclaration right,
                String rightKey) {
            return sameCallable(left, leftKey, right, rightKey);
        }

        @Override
        public boolean patch(ConstructorDeclaration current, ConstructorDeclaration incoming, Merge merge) {
            return NodeMerger.patchConstructor(current, incoming, merge.policy());
        }

        @Override
        public void rename(ConstructorDeclaration twin, BodyDeclaration<?> wanted, String newName) {
            throw new PayloadException("a constructor is renamed by renaming its type, not by RENAME");
        }

        @Override
        public Optional<BlockStmt> body(ConstructorDeclaration constructor) {
            return Optional.of(constructor.getBody());
        }

        @Override
        public void setBody(ConstructorDeclaration constructor, BlockStmt body) {
            constructor.setBody(body);
        }
    }

    private static final class CompactConstructorKind implements DeclarationKind<CompactConstructorDeclaration> {
        @Override
        public String key(CompactConstructorDeclaration compact) {
            return "compact-ctor()";
        }

        @Override
        public boolean patch(CompactConstructorDeclaration current, CompactConstructorDeclaration incoming,
                Merge merge) {
            return NodeMerger.patchCompactConstructor(current, incoming, merge.policy());
        }

        @Override
        public Optional<BlockStmt> body(CompactConstructorDeclaration compact) {
            return Optional.of(compact.getBody());
        }

        @Override
        public void setBody(CompactConstructorDeclaration compact, BlockStmt body) {
            compact.setBody(body);
        }
    }

    // --- values ---

    private static final class FieldKind implements DeclarationKind<FieldDeclaration> {
        @Override
        public String key(FieldDeclaration field) {
            return "field " + String.join(",", names(field));
        }

        /** Fields are the same member as soon as they declare one common name. */
        @Override
        public boolean same(FieldDeclaration left, String leftKey, FieldDeclaration right, String rightKey) {
            return !Collections.disjoint(names(left), names(right));
        }

        @Override
        public boolean patch(FieldDeclaration current, FieldDeclaration incoming, Merge merge) {
            return NodeMerger.patchField(current, incoming);
        }

        @Override
        public SimpleName nameNode(FieldDeclaration twin, BodyDeclaration<?> wanted) {
            return variable(twin, wanted).map(VariableDeclarator::getName).orElse(null);
        }

        @Override
        public void rename(FieldDeclaration twin, BodyDeclaration<?> wanted, String newName) {
            variable(twin, wanted).orElseThrow().setName(newName);
        }

        /** One variable of a multi-variable field is removed alone. */
        @Override
        public void remove(TypeDeclaration<?> container, FieldDeclaration twin, BodyDeclaration<?> wanted) {
            if (twin.getVariables().size() > 1 && wanted instanceof FieldDeclaration field) {
                twin.getVariables().removeIf(variable -> names(field).contains(variable.getNameAsString()));
                if (twin.getVariables().isEmpty()) {
                    twin.remove();   // the last variable went: an empty 'int ;' is not Java (N3)
                }
            } else {
                twin.remove();
            }
        }

        private static Optional<VariableDeclarator> variable(FieldDeclaration twin, BodyDeclaration<?> wanted) {
            if (!(wanted instanceof FieldDeclaration field)) {
                return Optional.empty();
            }
            String name = field.getVariable(0).getNameAsString();
            return twin.getVariables().stream().filter(v -> v.getNameAsString().equals(name)).findFirst();
        }

        private static List<String> names(FieldDeclaration field) {
            return field.getVariables().stream().map(VariableDeclarator::getNameAsString).toList();
        }
    }

    private static final class EnumConstantKind implements DeclarationKind<EnumConstantDeclaration> {
        @Override
        public String key(EnumConstantDeclaration constant) {
            return "enum-const " + constant.getNameAsString();
        }

        @Override
        public boolean patch(EnumConstantDeclaration current, EnumConstantDeclaration incoming, Merge merge) {
            return NodeMerger.patchEnumConstant(current, incoming);
        }

        @Override
        public SimpleName nameNode(EnumConstantDeclaration twin, BodyDeclaration<?> wanted) {
            return twin.getName();
        }

        @Override
        public void rename(EnumConstantDeclaration twin, BodyDeclaration<?> wanted, String newName) {
            twin.setName(newName);
        }

        @Override
        public void remove(TypeDeclaration<?> container, EnumConstantDeclaration twin, BodyDeclaration<?> wanted) {
            ((EnumDeclaration) container).getEntries().remove(twin);
        }
    }

    private static final class AnnotationMemberKind implements DeclarationKind<AnnotationMemberDeclaration> {
        /** The same key as the method spelling {@code String value();}: either parse is one member. */
        @Override
        public String key(AnnotationMemberDeclaration member) {
            return member.getNameAsString() + "()";
        }

        @Override
        public boolean patch(AnnotationMemberDeclaration current, AnnotationMemberDeclaration incoming,
                Merge merge) {
            return NodeMerger.patchAnnotationMember(current, incoming);
        }
    }

    // --- types ---

    private static final class ClassKind implements TypeKind<ClassOrInterfaceDeclaration> {
        @Override
        public String kindName(ClassOrInterfaceDeclaration type) {
            return type.isInterface() ? "interface" : "class";
        }

        @Override
        public Set<String> clauses(ClassOrInterfaceDeclaration type) {
            return Set.of("extends", "implements", "permits");
        }

        @Override
        public boolean weaveSupertypes(ClassOrInterfaceDeclaration type, String extendsType,
                List<String> implementsTypes, List<String> permitsTypes, PayloadParser parser,
                Consumer<String> warn) {
            boolean changed = false;
            if (type.isInterface()) {
                // Interfaces spell every supertype as extends, and may have several.
                if (!extendsType.isBlank()) {
                    changed |= SuperTypeWeaver.addIfAbsent(type.getExtendedTypes(), extendsType, parser);
                }
            } else {
                changed |= SuperTypeWeaver.replaceSuperclass(type, extendsType, parser, warn);
            }
            changed |= TypeKind.addAll(type.isInterface() ? type.getExtendedTypes() : type.getImplementedTypes(),
                implementsTypes, parser);
            return changed | SuperTypeWeaver.applyPermits(type, permitsTypes, parser);
        }

        @Override
        public String headerDetails(ClassOrInterfaceDeclaration type) {
            return "" + type.isInterface() + type.getTypeParameters() + type.getExtendedTypes()
                + type.getImplementedTypes() + type.getPermittedTypes();
        }

        @Override
        public void replaceHeader(ClassOrInterfaceDeclaration current, ClassOrInterfaceDeclaration incoming) {
            current.setTypeParameters(incoming.getTypeParameters());
            current.setExtendedTypes(incoming.getExtendedTypes());
            current.setImplementedTypes(incoming.getImplementedTypes());
            current.setPermittedTypes(incoming.getPermittedTypes());
        }
    }

    private static final class EnumKind implements TypeKind<EnumDeclaration> {
        @Override
        public String kindName(EnumDeclaration type) {
            return "enum";
        }

        /** JavaParser keeps constants apart from members; identity scans must see both. */
        @Override
        public List<BodyDeclaration<?>> members(EnumDeclaration type) {
            List<BodyDeclaration<?>> all = new ArrayList<>(type.getEntries());
            all.addAll(type.getMembers());
            return all;
        }

        @Override
        public Set<String> clauses(EnumDeclaration type) {
            return Set.of("implements");
        }

        @Override
        public boolean weaveSupertypes(EnumDeclaration type, String extendsType, List<String> implementsTypes,
                List<String> permitsTypes, PayloadParser parser, Consumer<String> warn) {
            return TypeKind.addAll(type.getImplementedTypes(), implementsTypes, parser);
        }

        @Override
        public String headerDetails(EnumDeclaration type) {
            return type.getImplementedTypes().toString();
        }

        @Override
        public void replaceHeader(EnumDeclaration current, EnumDeclaration incoming) {
            current.setEntries(incoming.getEntries());
            current.setImplementedTypes(incoming.getImplementedTypes());
        }
    }

    private static final class AnnotationKind implements TypeKind<AnnotationDeclaration> {
        @Override
        public String kindName(AnnotationDeclaration type) {
            return "annotation";
        }
    }

    private static final class RecordKind implements TypeKind<RecordDeclaration> {
        @Override
        public String kindName(RecordDeclaration type) {
            return "record";
        }

        @Override
        public Set<String> clauses(RecordDeclaration type) {
            return Set.of("implements");
        }

        @Override
        public boolean weaveSupertypes(RecordDeclaration type, String extendsType, List<String> implementsTypes,
                List<String> permitsTypes, PayloadParser parser, Consumer<String> warn) {
            return TypeKind.addAll(type.getImplementedTypes(), implementsTypes, parser);
        }

        @Override
        public String headerDetails(RecordDeclaration type) {
            return "" + type.getTypeParameters() + type.getParameters() + type.getImplementedTypes();
        }

        @Override
        public void replaceHeader(RecordDeclaration current, RecordDeclaration incoming) {
            current.setTypeParameters(incoming.getTypeParameters());
            current.setParameters(incoming.getParameters());
            current.setImplementedTypes(incoming.getImplementedTypes());
        }
    }
}
