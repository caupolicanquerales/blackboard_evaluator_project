package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.NodeList;
import com.github.javaparser.ast.body.AnnotationDeclaration;
import com.github.javaparser.ast.body.AnnotationMemberDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.CallableDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.CompactConstructorDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.FieldDeclaration;
import com.github.javaparser.ast.body.InitializerDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.comments.Comment;
import com.github.javaparser.ast.expr.AssignExpr;
import com.github.javaparser.ast.expr.FieldAccessExpr;
import com.github.javaparser.ast.expr.ThisExpr;
import com.github.javaparser.ast.type.ArrayType;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;
import com.github.javaparser.ast.type.TypeParameter;
import com.github.javaparser.ast.type.WildcardType;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.function.Function;

/**
 * The one place that answers "are these the same thing": types (qualified or simple, with or
 * without arguments), callables (by javac's erasure rules) and members (by a total set of
 * per-declaration-kind keys). Decided on the AST, never on printed text.
 */
public final class Identity {

    private Identity() {
    }



    /**
     * Whether two members are the same member. The key is a coarse bucket (simple type
     * names); callables are then confirmed parameter by parameter on the AST, so
     * overloads that merely share simple names - {@code java.util.List} vs
     * {@code java.awt.List} - are never mistaken for twins.
     */
    public static boolean sameMember(BodyDeclaration<?> left, BodyDeclaration<?> right) {
        return sameMember(left, keyOf(left), right, keyOf(right));
    }

    /** {@link #sameMember(BodyDeclaration, BodyDeclaration)} with the keys already computed (callers cache them per pass). */
    public static boolean sameMember(BodyDeclaration<?> left, String leftKey, BodyDeclaration<?> right,
            String rightKey) {
        if (left instanceof FieldDeclaration && right instanceof FieldDeclaration) {
            return !Collections.disjoint(fieldNames(left), fieldNames(right));
        }
        String key = leftKey;
        if (!key.equals(rightKey)) {
            return false;
        }
        if (left instanceof CallableDeclaration<?> a && right instanceof CallableDeclaration<?> b) {
            return sameErasure(a.getParameters(), variablesOf(a.getTypeParameters()),
                b.getParameters(), variablesOf(b.getTypeParameters()));
        }
        return true;
    }

    public static boolean sameParameters(List<Parameter> actual, List<Parameter> expected) {
        if (actual.size() != expected.size()) {
            return false;
        }
        for (int index = 0; index < actual.size(); index++) {
            if (actual.get(index).isVarArgs() != expected.get(index).isVarArgs()
                    || !same(actual.get(index).getType(), expected.get(index).getType())) {
                return false;
            }
        }
        return true;
    }

    /** One identity rule per concrete declaration type; the set is closed (see DeclarationFirstTest). */
    private static final Map<Class<? extends BodyDeclaration<?>>, Function<BodyDeclaration<?>, String>> RULES =
        new LinkedHashMap<>();

    static {
        rule(CompactConstructorDeclaration.class, member -> "compact-ctor()");
        rule(ConstructorDeclaration.class, member -> "ctor(" + callableKey(member) + ")");
        rule(MethodDeclaration.class, member -> member.getNameAsString() + "(" + callableKey(member) + ")");
        // same key as the method spelling `String value();`: either parse of one member is one member
        rule(AnnotationMemberDeclaration.class, member -> member.getNameAsString() + "()");
        rule(EnumConstantDeclaration.class, member -> "enum-const " + member.getNameAsString());
        rule(ClassOrInterfaceDeclaration.class, member -> "type " + member.getNameAsString());
        rule(EnumDeclaration.class, member -> "type " + member.getNameAsString());
        rule(RecordDeclaration.class, member -> "type " + member.getNameAsString());
        rule(AnnotationDeclaration.class, member -> "type " + member.getNameAsString());
        rule(FieldDeclaration.class, member -> "field " + String.join(",", fieldNames(member)));
        // Initializer blocks carry no name: their identity is their own (normalized) text.
        rule(InitializerDeclaration.class, member -> "init " + canonical(member));
    }

    @SuppressWarnings("unchecked")
    private static <T extends BodyDeclaration<?>> void rule(Class<T> type, Function<T, String> key) {
        RULES.put(type, (Function<BodyDeclaration<?>, String>) (Function<?, String>) key);
    }

    /** The declaration types that have an identity rule. */
    public static Set<Class<? extends BodyDeclaration<?>>> supportedKinds() {
        return Collections.unmodifiableSet(RULES.keySet());
    }

    /** Total: a declaration type without a rule keys on its normalized text, never on nothing. */
    public static String keyOf(BodyDeclaration<?> member) {
        Function<BodyDeclaration<?>, String> rule = RULES.get(member.getClass());
        if (rule == null) {
            return "text " + canonical(member);
        }
        return rule.apply(member);
    }

    private static List<String> fieldNames(BodyDeclaration<?> member) {
        List<String> names = new ArrayList<>();
        ((FieldDeclaration) member).getVariables().forEach(variable -> names.add(variable.getNameAsString()));
        return names;
    }

    public static String paramKey(List<Parameter> parameters) {
        List<String> keys = new ArrayList<>();
        for (Parameter parameter : parameters) {
            keys.add(typeKey(parameter.getType())
                + (parameter.isVarArgs() ? "..." : ""));
        }
        return String.join(",", keys);
    }

    /**
     * The overload key javac uses: parameter types erased (type arguments dropped, the
     * callable's own type variables replaced by their first bound), so {@code f(List)} and
     * {@code f(List<String>)}, or {@code <T> f(T)} and {@code <U> f(U)}, are one method.
     */
    public static String callableKey(CallableDeclaration<?> callable) {
        Map<String, com.github.javaparser.ast.type.TypeParameter> variables =
            variablesOf(callable.getTypeParameters());
        List<String> keys = new ArrayList<>();
        for (Parameter parameter : callable.getParameters()) {
            keys.add(typeKey(erasure(parameter.getType(), variables))
                + (parameter.isVarArgs() ? "..." : ""));
        }
        return String.join(",", keys);
    }

    /** Layout- and comment-independent text of a node: literals are kept byte for byte. */
    public static String canonical(Node node) {
        return withoutComments(node).toString();
    }

    /** Structural (AST) equality, ignoring comments and layout but never literal content. */
    public static boolean sameStructure(Node left, Node right) {
        return withoutComments(left).equals(withoutComments(right));
    }

    private static Node withoutComments(Node node) {
        Node copy = node.clone();
        copy.getAllContainedComments().forEach(Comment::remove);
        copy.removeComment();
        return copy;
    }



    /** Overload identity: type arguments are compared only when both sides spell them (raw == parameterized). */
    public static boolean same(Type actual, Type expected) {
        return compare(actual, expected, false);
    }

    /** Supertype identity: {@code Foo<A>}, {@code Foo<B>} and raw {@code Foo} are three different clauses. */
    public static boolean sameWithArguments(Type actual, Type expected) {
        return compare(actual, expected, true);
    }

    /** The coarse bucket form of a type: simple names with their arguments, no qualification. */
    public static String typeKey(Type type) {
        if (type instanceof ArrayType array) {
            return typeKey(array.getComponentType()) + "[]";
        }
        if (type instanceof ClassOrInterfaceType declared) {
            String arguments = declared.getTypeArguments()
                .map(list -> "<" + String.join(",", list.stream().map(Identity::typeKey).toList()) + ">")
                .orElse("");
            return declared.getNameAsString() + arguments;
        }
        if (type instanceof WildcardType wildcard) {
            String extended = wildcard.getExtendedType().map(bound -> "extends" + typeKey(bound)).orElse("");
            String lower = wildcard.getSuperType().map(bound -> "super" + typeKey(bound)).orElse("");
            return "?" + extended + lower;
        }
        return type.asString().replaceAll("\\s+", "");
    }

    private static boolean compare(Type left, Type right, boolean strictArguments) {
        if (left instanceof ArrayType a && right instanceof ArrayType b) {
            return compare(a.getComponentType(), b.getComponentType(), strictArguments);
        }
        if (left instanceof ClassOrInterfaceType a && right instanceof ClassOrInterfaceType b) {
            return a.getNameAsString().equals(b.getNameAsString())
                && scopesAgree(scopeOf(a), scopeOf(b))
                && argumentsAgree(a, b, strictArguments);
        }
        if (left instanceof WildcardType a && right instanceof WildcardType b) {
            return optionalAgree(a.getExtendedType(), b.getExtendedType(), strictArguments)
                && optionalAgree(a.getSuperType(), b.getSuperType(), strictArguments);
        }
        if (left.getClass() != right.getClass()) {
            return false;
        }
        return left.asString().replaceAll("\\s+", "").equals(right.asString().replaceAll("\\s+", ""));
    }

    private static boolean argumentsAgree(ClassOrInterfaceType a, ClassOrInterfaceType b, boolean strict) {
        boolean aHas = a.getTypeArguments().isPresent();
        boolean bHas = b.getTypeArguments().isPresent();
        if (!aHas || !bHas) {
            return !strict || aHas == bHas;
        }
        var left = a.getTypeArguments().get();
        var right = b.getTypeArguments().get();
        if (left.size() != right.size()) {
            return false;
        }
        for (int index = 0; index < left.size(); index++) {
            if (!compare(left.get(index), right.get(index), strict)) {
                return false;
            }
        }
        return true;
    }

    private static boolean optionalAgree(Optional<? extends Type> a, Optional<? extends Type> b, boolean strict) {
        return a.isPresent() == b.isPresent() && (a.isEmpty() || compare(a.get(), b.get(), strict));
    }

    private static List<String> scopeOf(ClassOrInterfaceType type) {
        List<String> scope = new ArrayList<>();
        Optional<ClassOrInterfaceType> current = type.getScope();
        while (current.isPresent()) {
            scope.add(0, current.get().getNameAsString());
            current = current.get().getScope();
        }
        return scope;
    }

    /** Equal when one scope is a suffix of the other; an absent scope agrees with anything. */
    private static boolean scopesAgree(List<String> a, List<String> b) {
        List<String> shorter = a.size() <= b.size() ? a : b;
        List<String> longer = a.size() <= b.size() ? b : a;
        return longer.subList(longer.size() - shorter.size(), longer.size()).equals(shorter);
    }

    public static Map<String, TypeParameter> variablesOf(List<TypeParameter> parameters) {
        Map<String, TypeParameter> variables = new HashMap<>();
        parameters.forEach(parameter -> variables.put(parameter.getNameAsString(), parameter));
        return variables;
    }

    /** Same arity, same varargs-ness and pairwise equal erasures. */
    public static boolean sameErasure(List<Parameter> left, Map<String, TypeParameter> leftVariables,
            List<Parameter> right, Map<String, TypeParameter> rightVariables) {
        if (left.size() != right.size()) {
            return false;
        }
        for (int index = 0; index < left.size(); index++) {
            if (left.get(index).isVarArgs() != right.get(index).isVarArgs()
                    || !same(erasure(left.get(index).getType(), leftVariables),
                        erasure(right.get(index).getType(), rightVariables))) {
                return false;
            }
        }
        return true;
    }

    /** Erasure as javac sees it: generics cut to the raw type, the method's OWN type
     *  variables replaced by the erasure of their first bound ({@code Object} when unbounded). */
    public static Type erasure(Type type, Map<String, TypeParameter> variables) {
        if (type instanceof ArrayType array) {
            return new ArrayType(erasure(array.getComponentType(), variables));
        }
        if (type instanceof ClassOrInterfaceType declared) {
            TypeParameter variable = declared.getScope().isEmpty() ? variables.get(declared.getNameAsString()) : null;
            if (variable != null) {
                return variable.getTypeBound().isEmpty()
                    ? new ClassOrInterfaceType(null, "Object")
                    : erasure(variable.getTypeBound().get(0), Map.of());
            }
            ClassOrInterfaceType raw = declared.clone();
            raw.setTypeArguments((NodeList<Type>) null);
            return raw;
        }
        return type;
    }

}
