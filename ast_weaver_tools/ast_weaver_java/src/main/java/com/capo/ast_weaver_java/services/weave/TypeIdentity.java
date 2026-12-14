package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.type.ArrayType;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;
import com.github.javaparser.ast.type.WildcardType;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * Type comparison the way the overload rules see it, decided on the AST - never on printed
 * text. A simple spelling equals a qualified one ({@code List} == {@code java.util.List}),
 * but two DIFFERENT qualifications never collide ({@code java.util.List} != {@code java.awt.List}),
 * and a partially qualified scope matches when it is a suffix of the longer one
 * ({@code Map.Entry} == {@code java.util.Map.Entry}).
 */
public final class TypeIdentity {

    private TypeIdentity() {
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
    public static String key(Type type) {
        if (type instanceof ArrayType array) {
            return key(array.getComponentType()) + "[]";
        }
        if (type instanceof ClassOrInterfaceType declared) {
            String arguments = declared.getTypeArguments()
                .map(list -> "<" + String.join(",", list.stream().map(TypeIdentity::key).toList()) + ">")
                .orElse("");
            return declared.getNameAsString() + arguments;
        }
        if (type instanceof WildcardType wildcard) {
            String extended = wildcard.getExtendedType().map(bound -> "extends" + key(bound)).orElse("");
            String lower = wildcard.getSuperType().map(bound -> "super" + key(bound)).orElse("");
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
}
