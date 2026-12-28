package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.expr.SimpleName;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.NodeList;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

/** A kind that declares a type: adds what a type header and its supertype clauses are made of. */
interface TypeKind<T extends TypeDeclaration<?>> extends DeclarationKind<T> {

    /** The payload spelling of the kind: {@code class}, {@code interface}, {@code record}, ... */
    String kindName(T type);

    /** Every member the type declares, in the order javac reads them. */
    default List<BodyDeclaration<?>> members(T type) {
        return new ArrayList<>(type.getMembers());
    }

    /** The clauses ({@code extends}, {@code implements}, {@code permits}) the type can declare. */
    default Set<String> clauses(T type) {
        return Set.of();
    }

    default boolean weaveSupertypes(T type, String extendsType, List<String> implementsTypes,
            List<String> permitsTypes, PayloadParser parser, Consumer<String> warn) {
        return false;
    }

    /** The header parts beyond modifiers, annotations and name, for change detection. */
    default String headerDetails(T type) {
        return "";
    }

    /** REPLACE of a whole type: the parts beyond modifiers, annotations and members. */
    default void replaceHeader(T current, T incoming) {
    }

    @Override
    default String key(T type) {
        return "type " + type.getNameAsString();
    }

    @Override
    default NodeMerger.Policy defaultPolicy() {
        return NodeMerger.Policy.REPLACE;
    }

    @Override
    default boolean patch(T current, T incoming, Merge merge) {
        return NodeMerger.mergeType(current, incoming, merge.parser(), merge.outcomes(), merge.warn());
    }

    @Override
    default SimpleName nameNode(T twin, BodyDeclaration<?> wanted) {
        return twin.getName();
    }

    @Override
    default void rename(T twin, BodyDeclaration<?> wanted, String newName) {
        twin.setName(newName);
    }

    static boolean addAll(NodeList<ClassOrInterfaceType> clauses, List<String> names, PayloadParser parser) {
        boolean changed = false;
        for (String name : names) {
            if (!name.isBlank()) {
                changed |= SuperTypeWeaver.addIfAbsent(clauses, name, parser);
            }
        }
        return changed;
    }
}
